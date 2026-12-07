// .NET Framework 4.x; no network or third-party dependencies.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

public sealed class ChatCounter {
    public long CompletedTurns = 0;
    public long CompactedThrough = 0;
    public bool Pending = false;
    public List<string> CompletedTurnIds = new List<string>();
    public List<string> UserTurnIds = new List<string>();
    public List<string> IgnoredTurnIds = new List<string>();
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
internal sealed class LiveChat {
    public bool Busy;
    public int AwaitingStarts;
    public CompactOperation Compact;
    public List<string> Deferred = new List<string>();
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
    private const int Interval = 90;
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
    private static LiveChat Chat(string id) {
        LiveChat c; if (!Live.TryGetValue(id, out c)) { c = new LiveChat(); Live[id] = c; } return c;
    }
    private static ChatCounter Counter(string id) {
        ChatCounter c;
        if (!Counters.Chats.TryGetValue(id, out c)) { c = new ChatCounter(); Counters.Chats[id] = c; }
        if (c.CompletedTurnIds == null) c.CompletedTurnIds = new List<string>();
        if (c.UserTurnIds == null) c.UserTurnIds = new List<string>();
        if (c.IgnoredTurnIds == null) c.IgnoredTurnIds = new List<string>();
        c.Pending = c.CompletedTurns - c.CompactedThrough >= Interval;
        return c;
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
                if (!Counters.Chats.TryGetValue(entry.Key, out local)) { Counters.Chats[entry.Key] = entry.Value; continue; }
                ChatCounter other = entry.Value;
                if (other.CompletedTurnIds != null) foreach (string turn in other.CompletedTurnIds) if (!local.CompletedTurnIds.Contains(turn)) local.CompletedTurnIds.Add(turn);
                if (other.UserTurnIds != null) foreach (string turn in other.UserTurnIds) if (!local.UserTurnIds.Contains(turn)) local.UserTurnIds.Add(turn);
                if (other.IgnoredTurnIds != null) foreach (string turn in other.IgnoredTurnIds) if (!local.IgnoredTurnIds.Contains(turn)) local.IgnoredTurnIds.Add(turn);
                local.UserTurnIds.RemoveAll(delegate(string turn) { return local.CompletedTurnIds.Contains(turn) || local.IgnoredTurnIds.Contains(turn); });
                local.CompletedTurns = Math.Max(Math.Max(local.CompletedTurns, other.CompletedTurns), local.CompletedTurnIds.Count);
                local.CompactedThrough = Math.Max(local.CompactedThrough, other.CompactedThrough);
                local.Pending = local.CompletedTurns - local.CompactedThrough >= Interval;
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
        c.Pending = c.CompletedTurns - c.CompactedThrough >= Interval;
        Save();
        // A failed attempt stays pending. Forward the user's queued input now, then
        // retry after that turn finishes, or on the next start/resume after restart.
        ReleaseDeferred(thread);
    }
    private static void TryCompact(string thread) {
        if (!Enabled || String.IsNullOrEmpty(thread)) return;
        Save(); // Merge counters from any other app-server instance before deciding.
        LiveChat live = Chat(thread); ChatCounter c = Counter(thread);
        if (!c.Pending || live.Compact != null || live.Busy || live.AwaitingStarts != 0) return;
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
                    if (name != "turn/started" && name != "turn/completed" && name != "item/completed" && name != "thread/compacted") keep.Add(value);
                }
                caps["optOutNotificationMethods"] = keep; line = Json.Serialize(message);
            }
        }
        if (Enabled && method == "turn/start" && !String.IsNullOrEmpty(thread) && !bypassPending) {
            LiveChat live = Chat(thread);
            if (live.Compact != null || (Counter(thread).Pending && !live.Busy && live.AwaitingStarts == 0)) {
                live.Deferred.Add(line); TryCompact(thread); return;
            }
        }
        if (Enabled && id != null && !String.IsNullOrEmpty(thread) && (method == "turn/start" || method == "thread/resume")) {
            Requests[id] = new RequestInfo { Method = method, ThreadId = thread };
            if (method == "turn/start") Chat(thread).AwaitingStarts++;
        }
        SendChild(line);
    }
    private static void ServerLine(string line) {
        Dictionary<string, object> message = Parse(line);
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
            if (request.Method == "turn/start") {
                live.AwaitingStarts = Math.Max(0, live.AwaitingStarts - 1);
                if (Get(message, "error") == null) {
                    Dictionary<string, object> turn = Obj(Get(result, "turn"));
                    string turnId = Str(Get(turn, "id"));
                    RememberUserTurn(request.ThreadId, turnId);
                    if (!Counter(request.ThreadId).CompletedTurnIds.Contains(turnId)) live.Busy = true;
                }
                SendClient(line); TryCompact(request.ThreadId); return;
            }
            else if (request.Method == "thread/resume" && Get(message, "error") == null) {
                Dictionary<string, object> t = Obj(Get(result, "thread"));
                IEnumerable turns = Get(t, "turns") as IEnumerable;
                if (turns != null) foreach (object entry in turns) {
                    Dictionary<string, object> turn = Obj(entry);
                    if (Str(Get(turn, "status")) == "inProgress") {
                        live.Busy = true; RememberUserTurn(request.ThreadId, Str(Get(turn, "id")));
                    }
                }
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
            if (chat.Compact != null) chat.Compact.TurnId = turnID;
            else if (chat.AwaitingStarts > 0) RememberUserTurn(thread, turnID);
        }
        else if (method == "thread/compacted" || method == "item/completed") {
            if (chat.Compact != null && (method == "thread/compacted" || Str(Get(Obj(Get(p, "item")), "type")) == "contextCompaction")) {
                chat.Compact.SawCompaction = true;
                if (chat.Compact.TurnId == null) chat.Compact.TurnId = Str(Get(p, "turnId"));
            }
        }
        else if (method == "turn/completed") {
            chat.Busy = false;
            bool successful = Str(Get(trn, "status")) == "completed";
            if (chat.Compact != null && (chat.Compact.TurnId == turnID || ContainsCompaction(trn))) {
                bool compacted = successful && (chat.Compact.SawCompaction || ContainsCompaction(trn));
                SendClient(line); FinishCompact(thread, compacted); return;
            }
            ChatCounter c = Counter(thread);
            if (successful && !String.IsNullOrEmpty(turnID) && c.UserTurnIds.Contains(turnID) && !c.CompletedTurnIds.Contains(turnID)) {
                c.UserTurnIds.Remove(turnID); c.CompletedTurnIds.Add(turnID); c.CompletedTurns++;
                c.Pending = c.CompletedTurns - c.CompactedThrough >= Interval; Save();
            }
            else if (!successful && c.UserTurnIds.Remove(turnID)) { if (!c.IgnoredTurnIds.Contains(turnID)) c.IgnoredTurnIds.Add(turnID); Save(); }
            SendClient(line); TryCompact(thread); return;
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
    public static int Main(string[] args) {
        try {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string real = Environment.GetEnvironmentVariable("COMPANY_REAL_CODEX");
            if (String.IsNullOrWhiteSpace(real)) real = Path.Combine(root, "app", "resources", "codex.exe");
            if (!File.Exists(real) || String.Equals(Path.GetFullPath(real), Path.GetFullPath(System.Reflection.Assembly.GetExecutingAssembly().Location), StringComparison.OrdinalIgnoreCase)) {
                Console.Error.WriteLine("Company Chat: bundled command-line engine was not found."); return 127;
            }
            bool stdio = IsStdioServer(args);
            ProcessStartInfo start = new ProcessStartInfo(real);
            List<string> quoted = new List<string>(); foreach (string arg in args) quoted.Add(Quote(arg));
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
            string serverLine; while ((serverLine = Child.StandardOutput.ReadLine()) != null) lock (Gate) ServerLine(serverLine);
            Child.WaitForExit(); watchdog.Dispose(); errors.Join(1000); return Child.ExitCode;
        } catch {
            Console.Error.WriteLine("Company Chat: command-line bridge stopped unexpectedly.");
            try { if (Child != null && !Child.HasExited) Child.Kill(); } catch {}
            return 1;
        }
    }
}
