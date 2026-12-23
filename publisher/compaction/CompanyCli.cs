// .NET Framework 4.x; stdio bridge and local-broker routing; no third-party dependencies.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

public sealed class ChatCounter {
    public long CompletedTurns = 0;
    public long CompactedThrough = 0;
    public bool Pending = false;
    public List<string> CompletedTurnIds = new List<string>();
    public List<string> UserTurnIds = new List<string>();
    public List<string> IgnoredTurnIds = new List<string>();
    public long ModelResponsesSinceCompaction = 0;
    public bool LimitRepairPending = false;
    public List<string> SeenModelUsageIds = new List<string>();
    public List<string> ModelResponseIds = new List<string>();
    public List<string> CompactedModelResponseIds = new List<string>();
    public List<string> LimitTurnIds = new List<string>();
    public List<string> RepairedLimitTurnIds = new List<string>();
}
public sealed class CounterFile {
    public int Version = 1;
    public Dictionary<string, ChatCounter> Chats = new Dictionary<string, ChatCounter>();
}
internal sealed class RequestInfo {
    public string Method;
    public string ThreadId;
}
internal sealed class CompactOperation {
    public string RequestId;
    public string TurnId;
    public long Through;
    public bool SawCompaction;
    public DateTime StartedUtc;
}
internal sealed class CompactionProof {
    public long UserThrough;
    public List<string> Models;
    public List<string> Limits;
}
internal sealed class LiveChat {
    public bool Busy;
    public int AwaitingStarts;
    public CompactOperation Compact;
    public List<string> Deferred = new List<string>();
    public string ActiveTurnId;
    public bool ManualCompactExpected;
    public string ManualCompactTurnId;
    public bool CompactionItemActive;
    public Dictionary<string, CompactionProof> Proofs = new Dictionary<string, CompactionProof>();
}

public static class CompanyCli {
    private static readonly object Gate = new object();
    private static readonly JavaScriptSerializer Json = NewSerializer();
    private static readonly Dictionary<string, LiveChat> Live = new Dictionary<string, LiveChat>();
    private static readonly Dictionary<string, RequestInfo> Requests = new Dictionary<string, RequestInfo>();
    private static readonly Dictionary<string, string> InternalRequests = new Dictionary<string, string>();
    private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false);
    private static Process Child;
    private static StreamWriter ToChild;
    private static StreamWriter ToClient;
    private static CounterFile Counters;
    private static string CounterPath;
    private static bool Enabled = true;
    private const int Interval = 95;
    private static bool StorageWarning;
    private static Mutex StorageMutex;
    private static int CompactTimeoutSeconds = 180;

    private static JavaScriptSerializer NewSerializer() {
        JavaScriptSerializer j = new JavaScriptSerializer();
        j.MaxJsonLength = Int32.MaxValue; j.RecursionLimit = 256;
        return j;
    }
    private static Dictionary<string, object> Obj(object o) { return o as Dictionary<string, object>; }
    private static object Get(Dictionary<string, object> d, string k) { object v; return d != null && d.TryGetValue(k, out v) ? v : null; }
    private static string Str(object o) { return o == null ? null : Convert.ToString(o, System.Globalization.CultureInfo.InvariantCulture); }
    private static Dictionary<string, object> Parse(string s) { try { return Obj(Json.DeserializeObject(s)); } catch { return null; } }
    private static string IdKey(object id) { return id == null ? null : Json.Serialize(id); }
    private const string InvalidCredentialHelp = "The provider rejected this saved API key (401). Open the model menu, choose Manage API keys…, then replace the affected key. Credentials are not switched automatically for authentication failures.";
    private static bool InvalidCredentialText(string value) {
        return !String.IsNullOrEmpty(value) && Regex.IsMatch(value,
            @"(?i)(invalid_api_key|incorrect api key provided|invalid or incorrect api key|api key[^\r\n]{0,80}(?:invalid|incorrect))",
            RegexOptions.CultureInvariant);
    }
    private static bool ContainsInvalidCredential(object value) {
        string text = value as string;
        if (text != null) return InvalidCredentialText(text);
        Dictionary<string, object> map = Obj(value);
        if (map != null) { foreach (object child in map.Values) if (ContainsInvalidCredential(child)) return true; return false; }
        IEnumerable values = value as IEnumerable;
        if (values != null && !(value is string)) foreach (object child in values) if (ContainsInvalidCredential(child)) return true;
        return false;
    }
    private static bool ContainsUnverifiedOpaqueContext(object value) {
        Dictionary<string, object> map = Obj(value);
        if (map != null) {
            if (Str(Get(map, "code")) == "opaque_context_credential_unknown") return true;
            foreach (object child in map.Values) if (ContainsUnverifiedOpaqueContext(child)) return true;
            return false;
        }
        IEnumerable values = value as IEnumerable;
        if (values != null && !(value is string)) foreach (object child in values) if (ContainsUnverifiedOpaqueContext(child)) return true;
        return false;
    }
    private static string ProviderFailureHelp(object value) {
        string text = value as string, code = null;
        Dictionary<string, object> map = Obj(value);
        if (map != null) code = Str(Get(map, "code"));
        if (text != null) {
            Match classified = Regex.Match(text, "\"code\"\\s*:\\s*\"(provider_gateway_error|provider_unavailable|provider_timeout|provider_server_error)\"", RegexOptions.CultureInvariant);
            if (classified.Success) code = classified.Groups[1].Value;
            // Compatibility with 1.1.7's broker prose. Restrict this to native
            // loopback HTTP errors; ordinary assistant content is never handled.
            if (code == null && Regex.IsMatch(text, @"url:\s*http://127\.0\.0\.1:[0-9]+/v1/responses(?:\b|/)", RegexOptions.CultureInvariant)) {
                Match legacy = Regex.Match(text, @"unexpected status (502|503|504)\b", RegexOptions.CultureInvariant);
                bool recognized = text.Contains("provider_rejected") || text.Contains("The provider gateway failed (502).") || text.Contains("The provider is temporarily unavailable (503).") || text.Contains("The provider gateway timed out (504).");
                if (legacy.Success && recognized) code = legacy.Groups[1].Value == "502" ? "provider_gateway_error" : legacy.Groups[1].Value == "503" ? "provider_unavailable" : "provider_timeout";
                else if (Regex.IsMatch(text, @"unexpected status 5[0-9]{2}\b", RegexOptions.CultureInvariant) && text.Contains("The provider returned a server error.")) code = "provider_server_error";
            }
        }
        string explanation = code == "provider_gateway_error" ? "The provider gateway failed (502)." : code == "provider_unavailable" ? "The provider is temporarily unavailable (503)." : code == "provider_timeout" ? "The provider gateway timed out (504)." : code == "provider_server_error" ? "The provider returned a server error." : null;
        if (explanation != null) return explanation + " Execution status is unknown. Check any completed tool actions before retrying the failed message. Cube-GPT did not replay this request or switch API keys automatically. If it keeps happening, check the provider's service status.";
        if (map != null) { foreach (object child in map.Values) { string help = ProviderFailureHelp(child); if (help != null) return help; } }
        IEnumerable values = value as IEnumerable;
        if (values != null && !(value is string) && map == null) foreach (object child in values) { string help = ProviderFailureHelp(child); if (help != null) return help; }
        return null;
    }
    private static string ContextReviewCode(object value) {
        string text = value as string;
        if (text != null) {
            Match review = Regex.Match(text, @"\breview context ([A-F0-9]{8})\b", RegexOptions.CultureInvariant);
            return review.Success ? review.Groups[1].Value : null;
        }
        Dictionary<string, object> map = Obj(value);
        if (map != null) foreach (object child in map.Values) { string code = ContextReviewCode(child); if (code != null) return code; }
        return null;
    }
    private static object SanitizeErrorValue(object value, bool credentialFailure, bool preserveTurnLimit = false) {
        string text = value as string;
        if (text != null) {
            if (credentialFailure && InvalidCredentialText(text)) return InvalidCredentialHelp;
            string providerHelp = preserveTurnLimit || IsSessionTurnLimit(text) ? null : ProviderFailureHelp(text);
            if (providerHelp != null) return providerHelp;
            // Some native compact-task errors embed the rejected credential in
            // provider prose. Never relay a recognizable API-key value to UI/logs.
            return Regex.Replace(text, @"(?i)\bsk-[A-Za-z0-9_-]{12,}\b", "[redacted API key]", RegexOptions.CultureInvariant);
        }
        Dictionary<string, object> map = Obj(value);
        if (map != null) {
            bool childCredentialFailure = credentialFailure || ContainsInvalidCredential(map);
            bool unverifiedOpaqueContext = ContainsUnverifiedOpaqueContext(map);
            string reviewCode = unverifiedOpaqueContext ? ContextReviewCode(map) : null;
            bool childTurnLimit = preserveTurnLimit || IsSessionTurnLimit(map);
            string providerHelp = childTurnLimit ? null : ProviderFailureHelp(map);
            foreach (string key in new List<string>(map.Keys)) {
                if (key == "code" && Str(map[key]) == "invalid_api_key") continue;
                if (childCredentialFailure && (key == "message" || key == "detail" || key == "description") && map[key] is string)
                    map[key] = InvalidCredentialHelp;
                else if (unverifiedOpaqueContext && (key == "message" || key == "detail" || key == "description") && map[key] is string)
                    map[key] = "This conversation contains encrypted provider context that has not been verified. No context was omitted or sent. Open the model menu, choose Manage API keys, and " + (reviewCode == null ? "review the pending context" : "review context " + reviewCode) + ". Bind it only to the key used in the original conversation, then retry. If you cannot verify the original key, start a new chat with readable context.";
                else if (providerHelp != null && (key == "message" || key == "detail" || key == "description") && map[key] is string)
                    map[key] = providerHelp;
                else map[key] = SanitizeErrorValue(map[key], childCredentialFailure, childTurnLimit);
            }
            return map;
        }
        IList array = value as IList;
        if (array != null) {
            bool childCredentialFailure = credentialFailure || ContainsInvalidCredential(array);
            bool childTurnLimit = preserveTurnLimit || IsSessionTurnLimit(array);
            for (int i = 0; i < array.Count; i++) array[i] = SanitizeErrorValue(array[i], childCredentialFailure, childTurnLimit);
        }
        return value;
    }
    private static string SanitizeErrorLine(string line, Dictionary<string, object> message) {
        string method = Str(Get(message, "method"));
        Dictionary<string, object> p = Obj(Get(message, "params"));
        Dictionary<string, object> item = Obj(Get(p, "item"));
        bool errorMessage = Get(message, "error") != null || Get(Obj(Get(p, "turn")), "error") != null || method == "error" || Str(Get(item, "type")) == "error";
        if (!errorMessage) return line;
        bool credentialFailure = ContainsInvalidCredential(message);
        return Json.Serialize(SanitizeErrorValue(message, credentialFailure));
    }
    private static LiveChat Chat(string id) {
        LiveChat c; if (!Live.TryGetValue(id, out c)) { c = new LiveChat(); Live[id] = c; } return c;
    }
    private static ChatCounter Counter(string id) {
        ChatCounter c;
        if (!Counters.Chats.TryGetValue(id, out c)) { c = new ChatCounter(); Counters.Chats[id] = c; }
        Normalize(c);
        return c;
    }
    private static void Normalize(ChatCounter c) {
        if (c.CompletedTurnIds == null) c.CompletedTurnIds = new List<string>();
        if (c.UserTurnIds == null) c.UserTurnIds = new List<string>();
        if (c.IgnoredTurnIds == null) c.IgnoredTurnIds = new List<string>();
        if (c.SeenModelUsageIds == null) c.SeenModelUsageIds = new List<string>();
        if (c.ModelResponseIds == null) c.ModelResponseIds = new List<string>();
        if (c.CompactedModelResponseIds == null) c.CompactedModelResponseIds = new List<string>();
        if (c.LimitTurnIds == null) c.LimitTurnIds = new List<string>();
        if (c.RepairedLimitTurnIds == null) c.RepairedLimitTurnIds = new List<string>();
        c.ModelResponsesSinceCompaction = 0;
        foreach (string response in c.ModelResponseIds) if (!c.CompactedModelResponseIds.Contains(response)) c.ModelResponsesSinceCompaction++;
        c.LimitRepairPending = false;
        foreach (string turn in c.LimitTurnIds) if (!c.RepairedLimitTurnIds.Contains(turn)) { c.LimitRepairPending = true; break; }
        // Keep absolute per-chat boundaries when upgrading from an older interval.
        // For example, compactedThrough=80 must next reach95, not175.
        c.Pending = (c.CompletedTurns / Interval) * Interval > c.CompactedThrough || c.ModelResponsesSinceCompaction >= Interval || c.LimitRepairPending;
    }
    private static void MergeIds(List<string> local, List<string> other) {
        foreach (string id in other) if (!local.Contains(id)) local.Add(id);
    }
    private static void StorageFailed() {
        if (!StorageWarning) { Console.Error.WriteLine("Company Chat: unable to persist turn counters; check local application-data access."); StorageWarning = true; }
    }
    private static void Save() {
        if (!Enabled) return;
        string temp = CounterPath + "." + Process.GetCurrentProcess().Id + ".tmp";
        bool held = false;
        try {
            try { held = StorageMutex.WaitOne(10000); } catch (AbandonedMutexException) { held = true; }
            if (!held) { StorageFailed(); return; }
            CounterFile disk = ReadCounters(CounterPath);
            if (disk != null) foreach (KeyValuePair<string, ChatCounter> entry in disk.Chats) {
                ChatCounter local;
                if (!Counters.Chats.TryGetValue(entry.Key, out local)) { Normalize(entry.Value); Counters.Chats[entry.Key] = entry.Value; continue; }
                ChatCounter other = entry.Value;
                Normalize(local); Normalize(other);
                if (other.CompletedTurnIds != null) foreach (string turn in other.CompletedTurnIds) if (!local.CompletedTurnIds.Contains(turn)) local.CompletedTurnIds.Add(turn);
                if (other.UserTurnIds != null) foreach (string turn in other.UserTurnIds) if (!local.UserTurnIds.Contains(turn)) local.UserTurnIds.Add(turn);
                if (other.IgnoredTurnIds != null) foreach (string turn in other.IgnoredTurnIds) if (!local.IgnoredTurnIds.Contains(turn)) local.IgnoredTurnIds.Add(turn);
                local.UserTurnIds.RemoveAll(delegate(string turn) { return local.CompletedTurnIds.Contains(turn) || local.IgnoredTurnIds.Contains(turn); });
                local.CompletedTurns = Math.Max(Math.Max(local.CompletedTurns, other.CompletedTurns), local.CompletedTurnIds.Count);
                local.CompactedThrough = Math.Max(local.CompactedThrough, other.CompactedThrough);
                MergeIds(local.SeenModelUsageIds, other.SeenModelUsageIds);
                MergeIds(local.ModelResponseIds, other.ModelResponseIds);
                MergeIds(local.CompactedModelResponseIds, other.CompactedModelResponseIds);
                MergeIds(local.LimitTurnIds, other.LimitTurnIds);
                MergeIds(local.RepairedLimitTurnIds, other.RepairedLimitTurnIds);
                Normalize(local);
            }
            Directory.CreateDirectory(Path.GetDirectoryName(CounterPath));
            using (FileStream f = new FileStream(temp, FileMode.Create, FileAccess.Write, FileShare.None)) {
                byte[] bytes = Utf8.GetBytes(Json.Serialize(Counters)); f.Write(bytes, 0, bytes.Length); f.Flush(true);
            }
            if (File.Exists(CounterPath)) File.Replace(temp, CounterPath, CounterPath + ".bak", true);
            else File.Move(temp, CounterPath);
        } catch { StorageFailed(); try { File.Delete(temp); } catch {} }
        finally { if (held) StorageMutex.ReleaseMutex(); }
    }
    private static CounterFile ReadCounters(string path) {
        try {
            if (!File.Exists(path)) return null;
            CounterFile f = Json.Deserialize<CounterFile>(File.ReadAllText(path, Utf8));
            if (f == null || f.Version != 1 || f.Chats == null) return null;
            return f;
        } catch { return null; }
    }
    private static void Configure(string root) {
        string settingsPath = Path.Combine(root, "compaction-settings.json");
        if (File.Exists(settingsPath)) {
            Dictionary<string, object> settings = Parse(File.ReadAllText(settingsPath, Utf8));
            if (Get(settings, "enabled") is bool) Enabled = (bool)Get(settings, "enabled");
        }
        string stateRoot = Environment.GetEnvironmentVariable("COMPANY_COMPACTION_STATE_DIR");
        if (String.IsNullOrWhiteSpace(stateRoot)) stateRoot = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ChatGPT-Company-Xingchi", "Compaction");
        CounterPath = Path.Combine(stateRoot, "turn-counters.json");
        int timeout;
        if (Int32.TryParse(Environment.GetEnvironmentVariable("COMPANY_COMPACTION_TIMEOUT_SECONDS"), out timeout) && timeout >= 1 && timeout <= 3600) CompactTimeoutSeconds = timeout;
        StorageMutex = new Mutex(false, "Local\\CompanyChatCounters-" + Hash(Path.GetFullPath(CounterPath).ToUpperInvariant()));
        Counters = ReadCounters(CounterPath) ?? ReadCounters(CounterPath + ".bak") ?? new CounterFile();
    }
    private static string Hash(string value) {
        using (SHA256 sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(Utf8.GetBytes(value))).Replace("-", "");
    }
    private static void SendChild(string line) { ToChild.WriteLine(line); ToChild.Flush(); }
    private static void SendClient(string line) { ToClient.WriteLine(line); ToClient.Flush(); }
    private static void RememberUserTurn(string thread, string turn) {
        if (String.IsNullOrEmpty(turn)) return;
        ChatCounter c = Counter(thread);
        if (!c.UserTurnIds.Contains(turn) && !c.CompletedTurnIds.Contains(turn) && !c.IgnoredTurnIds.Contains(turn)) { c.UserTurnIds.Add(turn); Save(); }
    }
    private static bool ContainsCompaction(Dictionary<string, object> turn) {
        IEnumerable items = Get(turn, "items") as IEnumerable;
        if (items != null) foreach (object item in items) if (Str(Get(Obj(item), "type")) == "contextCompaction") return true;
        return false;
    }
    private static void ObserveUsage(string thread, Dictionary<string, object> p) {
        Dictionary<string, object> usage = Obj(Get(p, "tokenUsage"));
        Dictionary<string, object> total = Obj(Get(usage, "total"));
        if (total == null || Get(total, "totalTokens") == null) return;
        // Cumulative usage, rather than the notification count, deduplicates
        // repeated snapshots and replay after restart. Never retain response text.
        string fingerprint = Hash(Json.Serialize(new object[] {
            Get(total, "totalTokens"), Get(total, "inputTokens"), Get(total, "outputTokens"),
            Get(total, "cachedInputTokens"), Get(total, "reasoningOutputTokens"), Get(total, "cacheWriteInputTokens")
        }));
        ChatCounter c = Counter(thread);
        if (c.SeenModelUsageIds.Contains(fingerprint)) return;
        c.SeenModelUsageIds.Add(fingerprint);
        LiveChat live = Chat(thread);
        if (live.Compact == null && !live.ManualCompactExpected && live.ManualCompactTurnId == null && !live.CompactionItemActive)
            c.ModelResponseIds.Add(fingerprint);
        Normalize(c); Save();
    }
    private static bool IsSessionTurnLimit(object value) {
        string text = value as string;
        if (text != null) return Regex.IsMatch(text, @"(?<![A-Za-z0-9_])session_turn_limit_exceeded(?![A-Za-z0-9_])", RegexOptions.CultureInvariant);
        Dictionary<string, object> d = Obj(value);
        if (d != null) { foreach (object entry in d.Values) if (IsSessionTurnLimit(entry)) return true; }
        else {
            IEnumerable entries = value as IEnumerable;
            if (entries != null) foreach (object entry in entries) if (IsSessionTurnLimit(entry)) return true;
        }
        return false;
    }
    private static void ObserveLimit(string thread, string turn, object error) {
        if (!IsSessionTurnLimit(error)) return;
        ChatCounter c = Counter(thread);
        if (String.IsNullOrEmpty(turn)) turn = Chat(thread).ActiveTurnId;
        if (String.IsNullOrEmpty(turn)) turn = "unidentified-limit:" + Hash(Json.Serialize(error));
        if (!c.LimitTurnIds.Contains(turn)) { c.LimitTurnIds.Add(turn); Normalize(c); Save(); }
    }
    private static void ObserveCompaction(string thread, string turn) {
        LiveChat live = Chat(thread);
        if (String.IsNullOrEmpty(turn)) turn = live.ActiveTurnId;
        if (String.IsNullOrEmpty(turn) || live.Proofs.ContainsKey(turn)) return;
        ChatCounter c = Counter(thread);
        live.Proofs[turn] = new CompactionProof {
            UserThrough = (c.CompletedTurns / Interval) * Interval,
            Models = new List<string>(c.ModelResponseIds), Limits = new List<string>(c.LimitTurnIds)
        };
    }
    private static void ApplyCompaction(string thread, string turn) {
        LiveChat live = Chat(thread); CompactionProof proof;
        if (String.IsNullOrEmpty(turn) || !live.Proofs.TryGetValue(turn, out proof)) return;
        ChatCounter c = Counter(thread);
        MergeIds(c.CompactedModelResponseIds, proof.Models); MergeIds(c.RepairedLimitTurnIds, proof.Limits);
        c.CompactedThrough = Math.Max(c.CompactedThrough, proof.UserThrough);
        live.Proofs.Remove(turn); Normalize(c); Save();
    }
    private static void ReleaseDeferred(string thread) {
        LiveChat live = Chat(thread);
        string[] lines = live.Deferred.ToArray(); live.Deferred.Clear();
        foreach (string line in lines) ClientLine(line, true);
    }
    private static void FinishCompact(string thread, bool success) {
        LiveChat live = Chat(thread); CompactOperation op = live.Compact;
        if (op == null) return;
        live.Compact = null; live.Busy = false;
        ChatCounter c = Counter(thread);
        if (success) c.CompactedThrough = Math.Max(c.CompactedThrough, op.Through);
        Normalize(c);
        Save();
        // A failed attempt stays pending. Forward the user's queued input now, then
        // retry after that turn finishes, or on the next start/resume after restart.
        ReleaseDeferred(thread);
    }
    private static void TryCompact(string thread) {
        if (!Enabled || String.IsNullOrEmpty(thread)) return;
        Save(); // Merge counters from any other app-server instance before deciding.
        LiveChat live = Chat(thread); ChatCounter c = Counter(thread);
        if (!c.Pending || live.Compact != null || live.Busy || live.AwaitingStarts != 0 || live.ManualCompactExpected || live.ManualCompactTurnId != null) return;
        string id = "company-compact:" + Guid.NewGuid().ToString("N");
        live.Compact = new CompactOperation { RequestId = id, Through = (c.CompletedTurns / Interval) * Interval, StartedUtc = DateTime.UtcNow };
        InternalRequests[IdKey(id)] = thread;
        Save();
        SendChild(Json.Serialize(new { id = id, method = "thread/compact/start", @params = new { threadId = thread } }));
    }
    private static void ClientLine(string line, bool bypassPending) {
        Dictionary<string, object> message = Parse(line);
        string method = Str(Get(message, "method"));
        Dictionary<string, object> p = Obj(Get(message, "params"));
        string thread = Str(Get(p, "threadId"));
        string id = IdKey(Get(message, "id"));
        if (Enabled && method == "initialize") {
            // The proxy needs these lifecycle notifications even if the desktop
            // suppresses them. Preserve every other negotiated capability.
            Dictionary<string, object> caps = Obj(Get(p, "capabilities"));
            IEnumerable suppressed = Get(caps, "optOutNotificationMethods") as IEnumerable;
            if (suppressed != null) {
                List<object> keep = new List<object>();
                foreach (object value in suppressed) {
                    string name = Str(value);
                    if (name != "turn/started" && name != "turn/completed" && name != "item/started" && name != "item/completed" && name != "thread/compacted" && name != "thread/tokenUsage/updated" && name != "error") keep.Add(value);
                }
                caps["optOutNotificationMethods"] = keep; line = Json.Serialize(message);
            }
        }
        if (Enabled && method == "turn/start" && !String.IsNullOrEmpty(thread) && !bypassPending) {
            LiveChat live = Chat(thread);
            if (live.Compact != null || live.ManualCompactExpected || live.ManualCompactTurnId != null || (Counter(thread).Pending && !live.Busy && live.AwaitingStarts == 0)) {
                live.Deferred.Add(line); TryCompact(thread); return;
            }
        }
        if (Enabled && id != null && !String.IsNullOrEmpty(thread) && (method == "turn/start" || method == "thread/resume" || method == "thread/compact/start")) {
            Requests[id] = new RequestInfo { Method = method, ThreadId = thread };
            if (method == "turn/start") Chat(thread).AwaitingStarts++;
            if (method == "thread/compact/start") Chat(thread).ManualCompactExpected = true;
        }
        SendChild(line);
    }
    private static void ServerLine(string line) {
        Dictionary<string, object> message = Parse(line);
        if (message != null) line = SanitizeErrorLine(line, message);
        message = Parse(line);
        string id = IdKey(Get(message, "id"));
        string method = Str(Get(message, "method"));
        string internalThread;
        // Hide only our private responses. Forward server requests and every
        // notification, including the visible compaction item, unchanged.
        if (Enabled && method == null && id != null && InternalRequests.TryGetValue(id, out internalThread)) {
            InternalRequests.Remove(id);
            CompactOperation op = Chat(internalThread).Compact;
            if (Get(message, "error") != null && op != null && IdKey(op.RequestId) == id) FinishCompact(internalThread, false);
            return;
        }
        RequestInfo request;
        if (Enabled && method == null && id != null && Requests.TryGetValue(id, out request)) {
            Requests.Remove(id);
            Dictionary<string, object> result = Obj(Get(message, "result"));
            LiveChat live = Chat(request.ThreadId);
            if (request.Method == "thread/compact/start") {
                if (Get(message, "error") != null) { live.ManualCompactExpected = false; ReleaseDeferred(request.ThreadId); }
                SendClient(line); return;
            }
            if (request.Method == "turn/start") {
                live.AwaitingStarts = Math.Max(0, live.AwaitingStarts - 1);
                if (Get(message, "error") == null) {
                    Dictionary<string, object> turn = Obj(Get(result, "turn"));
                    string turnId = Str(Get(turn, "id"));
                    RememberUserTurn(request.ThreadId, turnId);
                    ChatCounter known = Counter(request.ThreadId);
                    if (!known.CompletedTurnIds.Contains(turnId) && !known.IgnoredTurnIds.Contains(turnId)) live.Busy = true;
                }
                SendClient(line); TryCompact(request.ThreadId); return;
            }
            else if (request.Method == "thread/resume" && Get(message, "error") == null) {
                Dictionary<string, object> t = Obj(Get(result, "thread"));
                IEnumerable turns = Get(t, "turns") as IEnumerable;
                Dictionary<string, object> latest = null;
                if (turns != null) foreach (object entry in turns) {
                    Dictionary<string, object> turn = Obj(entry);
                    latest = turn;
                    if (Str(Get(turn, "status")) == "inProgress") {
                        live.Busy = true; live.ActiveTurnId = Str(Get(turn, "id")); RememberUserTurn(request.ThreadId, live.ActiveTurnId);
                    }
                }
                // Resume can be the first observation of a provider-limit failure
                // from before this proxy was installed. Older errors are history.
                if (latest != null && Str(Get(latest, "status")) == "failed")
                    ObserveLimit(request.ThreadId, Str(Get(latest, "id")), Get(latest, "error"));
                SendClient(line); TryCompact(request.ThreadId); return;
            }
        }
        Dictionary<string, object> p = Obj(Get(message, "params"));
        string thread = Str(Get(p, "threadId"));
        if (!Enabled || String.IsNullOrEmpty(thread)) { SendClient(line); return; }
        LiveChat chat = Chat(thread);
        Dictionary<string, object> trn = Obj(Get(p, "turn"));
        string turnID = Str(Get(trn, "id"));
        if (method == "turn/started") {
            chat.Busy = true;
            chat.ActiveTurnId = turnID;
            if (chat.Compact != null) chat.Compact.TurnId = turnID;
            else if (chat.ManualCompactExpected) { chat.ManualCompactExpected = false; chat.ManualCompactTurnId = turnID; }
            else if (chat.AwaitingStarts > 0) RememberUserTurn(thread, turnID);
        }
        else if (method == "thread/tokenUsage/updated") {
            ObserveUsage(thread, p);
            SendClient(line); TryCompact(thread); return;
        }
        else if (method == "error") {
            ObserveLimit(thread, Str(Get(p, "turnId")), Get(p, "error") ?? Get(p, "message"));
            SendClient(line); TryCompact(thread); return;
        }
        else if (method == "item/started" && Str(Get(Obj(Get(p, "item")), "type")) == "contextCompaction") {
            chat.CompactionItemActive = true;
        }
        else if (method == "thread/compacted" || method == "item/completed") {
            if (method == "thread/compacted" || Str(Get(Obj(Get(p, "item")), "type")) == "contextCompaction") {
                ObserveCompaction(thread, Str(Get(p, "turnId")));
                chat.CompactionItemActive = false;
            }
            if (chat.Compact != null && (method == "thread/compacted" || Str(Get(Obj(Get(p, "item")), "type")) == "contextCompaction")) {
                chat.Compact.SawCompaction = true;
                if (chat.Compact.TurnId == null) chat.Compact.TurnId = Str(Get(p, "turnId"));
            }
        }
        else if (method == "turn/completed") {
            chat.Busy = false;
            chat.ActiveTurnId = null; chat.CompactionItemActive = false;
            bool successful = Str(Get(trn, "status")) == "completed";
            ObserveLimit(thread, turnID, Get(trn, "error"));
            if (successful) {
                if (ContainsCompaction(trn)) ObserveCompaction(thread, turnID);
                ApplyCompaction(thread, turnID);
            } else if (turnID != null) chat.Proofs.Remove(turnID);
            bool manualCompleted = chat.ManualCompactTurnId == turnID && turnID != null;
            if (manualCompleted) chat.ManualCompactTurnId = null;
            if (chat.Compact != null && (chat.Compact.TurnId == turnID || ContainsCompaction(trn))) {
                bool compacted = successful && (chat.Compact.SawCompaction || ContainsCompaction(trn));
                SendClient(line); FinishCompact(thread, compacted); return;
            }
            ChatCounter c = Counter(thread);
            if (successful && !String.IsNullOrEmpty(turnID) && c.UserTurnIds.Contains(turnID) && !c.CompletedTurnIds.Contains(turnID)) {
                c.UserTurnIds.Remove(turnID); c.CompletedTurnIds.Add(turnID); c.CompletedTurns++;
                Normalize(c); Save();
            }
            else if (!successful && c.UserTurnIds.Remove(turnID)) { if (!c.IgnoredTurnIds.Contains(turnID)) c.IgnoredTurnIds.Add(turnID); Save(); }
            SendClient(line); TryCompact(thread);
            if (manualCompleted && chat.Compact == null) ReleaseDeferred(thread);
            return;
        }
        SendClient(line);
    }
    private static string Quote(string value) {
        StringBuilder b = new StringBuilder("\""); int slashes = 0;
        foreach (char ch in value) {
            if (ch == '\\') { slashes++; continue; }
            if (ch == '"') b.Append('\\', slashes * 2 + 1); else b.Append('\\', slashes);
            slashes = 0; b.Append(ch);
        }
        b.Append('\\', slashes * 2); b.Append('"'); return b.ToString();
    }
    // The persistent profile keeps the real upstream endpoint. Only the child
    // invocation receives loopback overrides, so crashes cannot strand config.toml
    // pointing at a stopped broker and credentials never appear on its command line.
    private static List<string> BrokerArguments(string[] args, ProcessStartInfo start) {
        List<string> result = new List<string>(args);
        string sessionPath = Environment.GetEnvironmentVariable("CUBE_GPT_BROKER_SESSION");
        if (String.IsNullOrWhiteSpace(sessionPath)) return result;
        FileInfo info = new FileInfo(sessionPath);
        if (!info.Exists || info.Length > 16384 || (info.Attributes & FileAttributes.ReparsePoint) != 0)
            throw new InvalidOperationException("Invalid broker session.");
        Dictionary<string, object> session = Parse(File.ReadAllText(sessionPath, Utf8));
        Uri endpoint;
        string baseUrl = Str(Get(session, "baseUrl"));
        string token = Str(Get(session, "token"));
        string provider = Environment.GetEnvironmentVariable("CUBE_GPT_PROVIDER_ID");
        if (!Uri.TryCreate(baseUrl, UriKind.Absolute, out endpoint) || endpoint.Scheme != "http" ||
            endpoint.Host != "127.0.0.1" || endpoint.Port < 1 || endpoint.AbsolutePath.TrimEnd('/') != "/v1" ||
            endpoint.UserInfo.Length != 0 || endpoint.Query.Length != 0 || endpoint.Fragment.Length != 0 ||
            String.IsNullOrWhiteSpace(token) || token.Length < 32 || token.Length > 512 || Regex.IsMatch(token, @"\s") ||
            String.IsNullOrWhiteSpace(provider) || provider.Length > 256 || Regex.IsMatch(provider, @"[\x00-\x1f]"))
            throw new InvalidOperationException("Invalid broker configuration.");
        int brokerPid;
        if (!Int32.TryParse(Str(Get(session, "pid")), out brokerPid) || brokerPid <= 0)
            throw new InvalidOperationException("Invalid broker process.");
        using (Process broker = Process.GetProcessById(brokerPid)) {
            if (broker.HasExited) throw new InvalidOperationException("Broker is not running.");
        }
        List<string> overrides = new List<string>();
        Action<string, string> add = delegate(string key, string value) { overrides.Add("-c"); overrides.Add(key + "=" + value); };
        // The CLI's dotted-path parser does not parse quoted path segments.
        // A TOML inline table preserves provider IDs containing dots or spaces,
        // and the runtime recursively merges these fields with the real profile.
        string providerOverrides = "{" + Json.Serialize(provider) + "={" +
            "base_url=" + Json.Serialize(baseUrl.TrimEnd('/')) + "," +
            "model_catalog_url=" + Json.Serialize(baseUrl.TrimEnd('/') + "/model-catalog") + "," +
            "env_key=\"CUBE_GPT_LOCAL_TOKEN\",requires_openai_auth=false," +
            "supports_websockets=false,request_max_retries=0,stream_max_retries=0}}";
        add("model_providers", providerOverrides);
        add("features.responses_websockets", "false");
        add("features.responses_websockets_v2", "false");
        // Last CLI override wins over earlier desktop defaults. Inserting directly
        // before the subcommand also leaves exec's positional prompt untouched.
        int at = result.FindIndex(delegate(string value) {
            return value == "app-server" || value == "exec" || value == "review" || value == "resume" || value == "fork";
        });
        if (at < 0) at = 0;
        result.InsertRange(at, overrides);
        start.EnvironmentVariables["CUBE_GPT_LOCAL_TOKEN"] = token;
        start.EnvironmentVariables["OPENAI_API_KEY"] = token;
        return result;
    }
    private static bool IsStdioServer(string[] args) {
        int server = Array.IndexOf(args, "app-server");
        if (server < 0) return false;
        for (int i = server + 1; i < args.Length; i++) {
            if (args[i] == "generate-json-schema" || args[i] == "generate-ts" || args[i] == "daemon" || args[i] == "proxy" || args[i] == "--print-startup-config" || args[i] == "--help" || args[i] == "-h") return false;
            if (args[i] == "--listen" && i + 1 < args.Length && args[i + 1] != "stdio://") return false;
            if (args[i].StartsWith("--listen=") && args[i] != "--listen=stdio://") return false;
        }
        return true;
    }
    private static int Passthrough(ProcessStartInfo start) {
        start.RedirectStandardInput = true; start.RedirectStandardOutput = true; start.RedirectStandardError = true; start.CreateNoWindow = true;
        using (Process direct = Process.Start(start)) {
            Thread input = new Thread(delegate() {
                try {
                    Stream source = Console.OpenStandardInput(); Stream destination = direct.StandardInput.BaseStream;
                    byte[] bytes = new byte[8192]; int count;
                    while ((count = source.Read(bytes, 0, bytes.Length)) != 0) { destination.Write(bytes, 0, count); destination.Flush(); }
                } catch {}
                finally { try { direct.StandardInput.Close(); } catch {} }
            }); input.IsBackground = true; input.Start();
            Thread error = new Thread(delegate() { try { direct.StandardError.BaseStream.CopyTo(Console.OpenStandardError()); } catch {} }); error.IsBackground = true; error.Start();
            direct.StandardOutput.BaseStream.CopyTo(Console.OpenStandardOutput());
            direct.WaitForExit(); error.Join(1000); return direct.ExitCode;
        }
    }
    // Electron's attached Windows children belong to libuv's kill-on-close job.
    // Run this fixed bridge detached, then create Windows PowerShell with a
    // hidden console and real redirected handles. PowerShell 5.1 itself cannot
    // start reliably under DETACHED_PROCESS. No provider state is used here.
    private static bool FullyQualifiedPath(string value) {
        if (String.IsNullOrWhiteSpace(value)) return false;
        string root = Path.GetPathRoot(value);
        return !String.IsNullOrEmpty(root) &&
            (Regex.IsMatch(root, @"\A[A-Za-z]:[\\/]\z") ||
             Regex.IsMatch(root, @"\A[\\/]{2}[^\\/]+[\\/][^\\/]+[\\/]?\z"));
    }
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool PeekNamedPipe(IntPtr pipe, IntPtr buffer, uint size,
        IntPtr bytesRead, out uint available, IntPtr bytesLeft);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool ReadFile(IntPtr file, byte[] buffer, uint count,
        out uint read, IntPtr overlapped);
    private static void ReadServerOutput() {
        // Native descendants can inherit the stdout writer and keep it open
        // after the actual app-server has exited. Drain its queued bytes, then
        // use the owner's exit as the boundary rather than waiting for EOF
        // from unrelated inherited handles. Never impose an output deadline.
        FileStream stream = (FileStream)Child.StandardOutput.BaseStream;
        IntPtr handle = stream.SafeFileHandle.DangerousGetHandle();
        byte[] bytes = new byte[16384]; char[] chars = new char[Utf8.GetMaxCharCount(bytes.Length)];
        Decoder decoder = Utf8.GetDecoder(); StringBuilder line = new StringBuilder();
        bool first = true, afterCr = false;
        Action<int> consume = delegate(int count) {
            for (int i = 0; i < count; i++) {
                char ch = chars[i];
                if (first) { first = false; if (ch == '\uFEFF') continue; }
                if (ch == '\n' && afterCr) { afterCr = false; continue; }
                if (ch == '\r' || ch == '\n') {
                    lock (Gate) ServerLine(line.ToString()); line.Length = 0; afterCr = ch == '\r';
                } else { afterCr = false; line.Append(ch); }
            }
        };
        while (true) {
            // Observe exit first, then peek: an empty pre-exit peek followed
            // by exit could otherwise discard the native process's last write.
            bool exited = Child.HasExited; uint available;
            if (!PeekNamedPipe(handle, IntPtr.Zero, 0, IntPtr.Zero, out available, IntPtr.Zero)) {
                int error = Marshal.GetLastWin32Error();
                if (error == 109 || error == 232) break;
                throw new System.ComponentModel.Win32Exception(error);
            }
            if (available == 0) { if (exited) break; Thread.Sleep(10); continue; }
            // FileStream.Read can prefetch beyond the requested count into its
            // private buffer, invisible to PeekNamedPipe. Read the handle only.
            uint read;
            if (!ReadFile(handle, bytes, Math.Min((uint)bytes.Length, available), out read, IntPtr.Zero)) {
                int error = Marshal.GetLastWin32Error();
                if (error == 109 || error == 232) break;
                throw new System.ComponentModel.Win32Exception(error);
            }
            if (read == 0) break;
            consume(decoder.GetChars(bytes, 0, (int)read, chars, 0, false));
        }
        consume(decoder.GetChars(bytes, 0, 0, chars, 0, true));
        if (line.Length != 0) lock (Gate) ServerLine(line.ToString());
    }
    private static int UpdateWorker(string[] args) {
        int owner;
        if (args.Length != 3 || !FullyQualifiedPath(args[1]) ||
            !Int32.TryParse(args[2], out owner) || owner <= 0 || owner.ToString() != args[2]) return 2;
        // Keep a drive root's separator: "C:" would resolve the helper relative
        // to that drive's current directory instead of beside this executable.
        string root = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
        string profile = Path.GetFullPath(args[1]);
        string script = Path.Combine(root, "Company-UpdateWorker.ps1");
        string system = Environment.GetEnvironmentVariable("SystemRoot");
        if (!FullyQualifiedPath(system) || !File.Exists(script)) return 2;
        ProcessStartInfo start = new ProcessStartInfo(Path.Combine(system, @"System32\WindowsPowerShell\v1.0\powershell.exe"));
        string[] command = { "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", script,
            "-InstallRoot", root, "-CompanyDataDirectory", profile, "-AppProcessId", args[2] };
        List<string> quoted = new List<string>(); foreach (string arg in command) quoted.Add(Quote(arg));
        start.Arguments = String.Join(" ", quoted.ToArray()); start.WorkingDirectory = root;
        start.UseShellExecute = false; start.CreateNoWindow = true;
        start.RedirectStandardInput = true; start.RedirectStandardOutput = true; start.RedirectStandardError = true;
        // Enforce the same public-download-only environment even when invoked
        // directly instead of through the trusted Electron controller.
        Dictionary<string, string> environment = new Dictionary<string, string>();
        foreach (string name in new [] { "SystemRoot", "SystemDrive", "WINDIR", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "USERPROFILE", "PATH", "PATHEXT", "COMSPEC" }) {
            string value = Environment.GetEnvironmentVariable(name); if (value != null) environment[name] = value;
        }
        // PowerShell and Windows caches need this before the worker script runs.
        if (!environment.ContainsKey("SystemDrive") || String.IsNullOrWhiteSpace(environment["SystemDrive"]))
            environment["SystemDrive"] = Path.GetPathRoot(Environment.SystemDirectory).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        start.EnvironmentVariables.Clear(); foreach (KeyValuePair<string, string> entry in environment) start.EnvironmentVariables[entry.Key] = entry.Value;
        using (Process helper = Process.Start(start)) {
            Thread input = new Thread(delegate() {
                try { Console.OpenStandardInput().CopyTo(helper.StandardInput.BaseStream); }
                catch { }
                finally { try { helper.StandardInput.Close(); } catch { } }
            }); input.IsBackground = true; input.Start();
            Thread errors = new Thread(delegate() { try { helper.StandardError.BaseStream.CopyTo(Stream.Null); } catch { } });
            errors.IsBackground = true; errors.Start();
            try { helper.StandardOutput.BaseStream.CopyTo(Console.OpenStandardOutput()); }
            catch { /* The old app may close its output pipe after final quit. */ }
            helper.WaitForExit(); errors.Join(1000); return helper.ExitCode;
        }
    }
    public static int Main(string[] args) {
        try {
            if (args.Length > 0 && args[0] == "--update-worker") return UpdateWorker(args);
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string real = Environment.GetEnvironmentVariable("COMPANY_REAL_CODEX");
            if (String.IsNullOrWhiteSpace(real)) real = Path.Combine(root, "app", "resources", "codex.exe");
            if (!File.Exists(real) || String.Equals(Path.GetFullPath(real), Path.GetFullPath(System.Reflection.Assembly.GetExecutingAssembly().Location), StringComparison.OrdinalIgnoreCase)) {
                Console.Error.WriteLine("Company Chat: bundled command-line engine was not found."); return 127;
            }
            bool stdio = IsStdioServer(args);
            ProcessStartInfo start = new ProcessStartInfo(real);
            List<string> effective = BrokerArguments(args, start);
            List<string> quoted = new List<string>(); foreach (string arg in effective) quoted.Add(Quote(arg));
            start.Arguments = String.Join(" ", quoted.ToArray()); start.UseShellExecute = false;
            if (!stdio) return Passthrough(start);
            Configure(root);
            start.RedirectStandardInput = true; start.RedirectStandardOutput = true; start.RedirectStandardError = true;
            start.StandardOutputEncoding = Utf8; start.StandardErrorEncoding = Utf8; start.CreateNoWindow = true;
            Child = Process.Start(start);
            ToChild = new StreamWriter(Child.StandardInput.BaseStream, Utf8); ToChild.AutoFlush = true;
            ToClient = new StreamWriter(Console.OpenStandardOutput(), Utf8); ToClient.AutoFlush = true;
            Timer watchdog = new Timer(delegate(object unused) {
                lock (Gate) {
                    try {
                        foreach (KeyValuePair<string, LiveChat> entry in Live) {
                            CompactOperation op = entry.Value.Compact;
                            if (op == null || (DateTime.UtcNow - op.StartedUtc).TotalSeconds < CompactTimeoutSeconds) continue;
                            if (!String.IsNullOrEmpty(op.TurnId)) {
                                string interrupt = "company-interrupt:" + Guid.NewGuid().ToString("N");
                                InternalRequests[IdKey(interrupt)] = entry.Key;
                                SendChild(Json.Serialize(new { id = interrupt, method = "turn/interrupt", @params = new { threadId = entry.Key, turnId = op.TurnId } }));
                            }
                            FinishCompact(entry.Key, false);
                        }
                    } catch {}
                }
            }, null, 5000, 5000);
            Thread input = new Thread(delegate() {
                try {
                    using (StreamReader reader = new StreamReader(Console.OpenStandardInput(), Utf8)) {
                        string line; while ((line = reader.ReadLine()) != null) lock (Gate) ClientLine(line, false);
                    }
                } catch {} finally { try { lock (Gate) ToChild.Close(); } catch {} }
            }); input.IsBackground = true; input.Start();
            Thread errors = new Thread(delegate() { try { Child.StandardError.BaseStream.CopyTo(Console.OpenStandardError()); } catch {} });
            errors.IsBackground = true; errors.Start();
            ReadServerOutput();
            Child.WaitForExit(); watchdog.Dispose(); errors.Join(1000); return Child.ExitCode;
        } catch {
            Console.Error.WriteLine("Company Chat: command-line bridge stopped unexpectedly.");
            try { if (Child != null && !Child.HasExited) Child.Kill(); } catch {}
            return 1;
        }
    }
}
