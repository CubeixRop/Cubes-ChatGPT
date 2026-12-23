// Cube-GPT local request manager. .NET Framework 4.x; no third-party dependencies.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

namespace CubeGpt.Broker {
    public sealed class KeyRecord {
        public string id, name, secret, endpoint;
        public string[] catalogModels;
        public string revision = Guid.NewGuid().ToString("N");
        public bool invalid;
        public Dictionary<string, bool> deniedModels = new Dictionary<string, bool>();
    }
    public sealed class Assignment { public string id; public bool enabled = true; }
    public sealed class Pool {
        public string model, primaryId;
        public bool automaticFallback = true;
        public bool parallelKeys;
        public List<string> fallbackIds = new List<string>();
        public List<Assignment> assignments = new List<Assignment>();
    }
    public sealed class Library {
        public int version = 1;
        public string endpoint, migratedId, legacyFingerprint, legacyNotice;
        public bool initialSetupComplete, legacyTrackingInitialized;
        public List<KeyRecord> keys = new List<KeyRecord>();
        public Dictionary<string, Pool> pools = new Dictionary<string, Pool>();
        public Dictionary<string, string> objects = new Dictionary<string, string>();
        public Dictionary<string, string> manualOpaqueBindings = new Dictionary<string, string>();
        public List<PendingOpaqueContext> pendingOpaqueContexts = new List<PendingOpaqueContext>();
    }
    public sealed class PendingOpaqueContext {
        public string id, index, model, boundIdentity;
        public string[] indices;
        public DateTime createdUtc;
    }
    public sealed class CapacityRule { public string code, scope; }
    public sealed class ProviderDefinition { public string id, name, endpoint, actorHeader; }
    internal sealed class CatalogProbe {
        public ProviderDefinition provider; public string[] models; public bool rejected, failed;
    }
    public sealed class ObjectOwnerRecord {
        public int version = 1;
        public string endpoint, index, owner;
    }
    internal sealed class Request {
        public TcpClient client; public NetworkStream stream;
        public string method, path;
        public Dictionary<string, string> headers = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        public byte[] body;
        public bool headersSent;
        public bool Closed { get { try { return client.Client.Poll(0, SelectMode.SelectRead) && client.Client.Available == 0; } catch { return true; } } }
    }
    internal sealed class Pending {
        public string id, model, status = "Waiting for capacity", keyId, pinned, pinnedRevision, initialEndpoint;
        public long sequence; public bool cancelled, retryRequested, libraryScope, credentialProbe, independentGeneration, portableGeneration;
        public DateTime? deadline;
        public HashSet<string> rejected = new HashSet<string>();
        public Dictionary<string, string> requiredOwners = new Dictionary<string, string>();
        public HashSet<string> initiallyUnknownOwners = new HashSet<string>();
    }
    internal sealed class BrokerError : Exception {
        public int status; public string code;
        public BrokerError(int status, string code, string message) : base(message) { this.status = status; this.code = code; }
    }
    public static class Program {
        static readonly object Gate = new object();
        static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);
        static readonly object NativeCatalogGate = new object();
        static Dictionary<string, Dictionary<string, object>> NativeModelPresets;
        static string NativeBaseInstructions;
        static Library State;
        static string Profile, Store, Endpoint, DefaultModel, Token, Session;
        static Uri ModelCatalog;
        static ProviderDefinition[] Providers;
        static bool DetectProviders;
        static int DetectionMilliseconds = 7000;
        static Dictionary<string, DateTime> Cooldowns = new Dictionary<string, DateTime>();
        static Dictionary<string, int> Inflight = new Dictionary<string, int>();
        static Dictionary<string, string> Capacity = new Dictionary<string, string>(StringComparer.Ordinal);
        static Dictionary<string, string> ObjectOwners = new Dictionary<string, string>();
        static Queue<string> ObjectOwnerOrder = new Queue<string>();
        static List<Pending> Queue = new List<Pending>();
        static Dictionary<string, Pending> Requests = new Dictionary<string, Pending>();
        static Dictionary<string, Tuple<string, DateTime>> Notices = new Dictionary<string, Tuple<string, DateTime>>();
        static long Sequence;
        static int RecoverySeconds = 60;
        static bool TestHttp;
        static TcpListener Listener;
        static Process Owner;
        static readonly object OwnerGate = new object();
        static JavaScriptSerializer Json() { return new JavaScriptSerializer { MaxJsonLength = 134217728, RecursionLimit = 256 }; }
        static Dictionary<string, object> Obj(object value) { return value as Dictionary<string, object>; }
        static object Get(Dictionary<string, object> value, string key) { object result; return value != null && value.TryGetValue(key, out result) ? result : null; }
        static string Str(object value) { return value == null ? null : Convert.ToString(value, CultureInfo.InvariantCulture); }
        static string Required(Dictionary<string, object> value, string key) { string s = Str(Get(value, key)); if (String.IsNullOrWhiteSpace(s)) throw new BrokerError(400, "missing_field", "Missing " + key + "."); return s; }
        static Dictionary<string, object> ParseJson(byte[] bytes) {
            try {
                string text = Utf8.GetString(bytes);
                // Reject duplicate member names before handing an unchanged body to a
                // provider that might otherwise interpret those names differently.
                Dictionary<string, object> result = Obj(Json().DeserializeObject(text));
                Stack<HashSet<string>> scopes = new Stack<HashSet<string>>();
                MatchCollection tokens = Regex.Matches(text, "\"(?:\\\\.|[^\"\\\\])*\"|[{}\\[\\]:,]|[^\\s{}\\[\\]:,]+", RegexOptions.CultureInvariant);
                for (int i = 0; i < tokens.Count; i++) {
                    string token = tokens[i].Value;
                    if (token == "{") scopes.Push(new HashSet<string>(StringComparer.Ordinal));
                    else if (token == "}") scopes.Pop();
                    else if (token.StartsWith("\"") && i + 1 < tokens.Count && tokens[i + 1].Value == ":") {
                        string name = Json().Deserialize<string>(token);
                        if (scopes.Count == 0 || !scopes.Peek().Add(name)) throw new BrokerError(400, "duplicate_json_member", "JSON member names must be unique.");
                    }
                }
                if (result == null) throw new BrokerError(400, "invalid_json", "JSON must be an object.");
                return result;
            } catch (BrokerError) { throw; }
            catch { throw new BrokerError(400, "invalid_json", "JSON is invalid."); }
        }
        static void LoadNativeCatalogDefaults() {
            if (NativeModelPresets != null && NativeBaseInstructions != null) return;
            lock (NativeCatalogGate) {
                if (NativeModelPresets != null && NativeBaseInstructions != null) return;
                Dictionary<string, Dictionary<string, object>> presets = new Dictionary<string, Dictionary<string, object>>(StringComparer.Ordinal);
                using (Stream models = typeof(Program).Assembly.GetManifestResourceStream("CubeGpt.Broker.CodexModels.json")) {
                    if (models == null) throw new InvalidOperationException("Pinned native model metadata is missing.");
                    using (StreamReader reader = new StreamReader(models, Utf8)) {
                        Dictionary<string, object> catalog = Obj(Json().DeserializeObject(reader.ReadToEnd()));
                        object[] items = Get(catalog, "models") as object[];
                        if (items == null || items.Length == 0) throw new InvalidOperationException("Pinned native model metadata is invalid.");
                        foreach (object item in items) {
                            Dictionary<string, object> preset = Obj(item);
                            string slug = Str(Get(preset, "slug"));
                            if (!String.IsNullOrWhiteSpace(slug) && !presets.ContainsKey(slug)) presets.Add(slug, preset);
                        }
                    }
                }
                string instructions;
                using (Stream prompt = typeof(Program).Assembly.GetManifestResourceStream("CubeGpt.Broker.CodexDefaultPrompt.txt")) {
                    if (prompt == null) throw new InvalidOperationException("Pinned native default instructions are missing.");
                    using (StreamReader reader = new StreamReader(prompt, Utf8)) instructions = reader.ReadToEnd();
                }
                if (presets.Count == 0 || String.IsNullOrWhiteSpace(instructions)) throw new InvalidOperationException("Pinned native model defaults are invalid.");
                NativeModelPresets = presets; NativeBaseInstructions = instructions;
            }
        }
        static Dictionary<string, object> UnknownNativeModel(string slug, int priority) {
            return new Dictionary<string, object> {
                { "slug", slug }, { "display_name", slug }, { "description", null },
                { "default_reasoning_level", null }, { "supported_reasoning_levels", new object[0] },
                { "shell_type", "unified_exec" }, { "visibility", "list" },
                { "supported_in_api", true }, { "priority", priority },
                { "additional_speed_tiers", new object[0] }, { "service_tiers", new object[0] },
                { "default_service_tier", null }, { "available_access_programs", null },
                { "availability_nux", null }, { "upgrade", null }, { "model_messages", null },
                { "base_instructions", NativeBaseInstructions },
                { "include_skills_usage_instructions", false }, { "include_plugin_usage_instructions", false },
                { "include_apps_usage_instructions", false }, { "supports_reasoning_summary_parameter", true },
                { "default_reasoning_summary", "auto" }, { "support_verbosity", false },
                { "default_verbosity", null }, { "apply_patch_tool_type", null },
                { "web_search_tool_type", "text" },
                { "truncation_policy", new Dictionary<string, object> { { "mode", "bytes" }, { "limit", 10000 } } },
                { "supports_image_detail_original", false }, { "context_window", 272000 },
                { "max_context_window", 272000 }, { "auto_compact_token_limit", null }, { "comp_hash", null },
                { "effective_context_window_percent", 95 }, { "experimental_supported_tools", new object[0] },
                { "input_modalities", new object[] { "text" } }, { "supports_search_tool", false },
                { "supports_experimental_context", false }, { "use_responses_lite", false },
                { "supports_reasoning_effort_updates", false }, { "node_repl_auto_review_required", false },
                { "node_repl_disabled", false }, { "auto_review_model_override", null },
                { "model_specialty", null }, { "tool_mode", null }, { "multi_agent_version", null },
                { "multi_agent_reasoning_effort", null }, { "multi_agent_tools_in_code_mode", null }
            };
        }
        // Allow company model selection before key setup. This is a local list
        // of client capabilities. Execution still requires provider permission.
        static bool CompanyCatalog() {
            return Endpoint == "https://api.xingchiapi.com/v1" && ModelCatalog.AbsoluteUri == Endpoint + "/models";
        }
        static readonly string[] CompanyModels = { "gpt-6.1-sol", "gpt-6.3-astra" };
        static object CompanyPicker() {
            LoadNativeCatalogDefaults();
            return new { models = CompanyModels.Select((slug, priority) => NativePreset(slug, priority)).ToArray() };
        }
        static Dictionary<string, object> NativePreset(string slug, int priority) {
            Dictionary<string, object> preset;
            if (!NativeModelPresets.TryGetValue(slug, out preset)) return UnknownNativeModel(slug, priority);
            var model = new Dictionary<string, object>(preset, StringComparer.Ordinal);
            model["visibility"] = "list"; model["supported_in_api"] = true; model["priority"] = priority;
            return model;
        }
        static byte[] NativeModelCatalog(byte[] content) {
            Dictionary<string, object> response;
            try { response = Obj(Json().DeserializeObject(Utf8.GetString(content))); }
            catch { return content; }
            object[] data = Get(response, "data") as object[];
            if (data == null) return content; // Preserve native and provider-specific catalog responses.
            LoadNativeCatalogDefaults();
            List<object> models = new List<object>();
            HashSet<string> seen = new HashSet<string>(StringComparer.Ordinal);
            foreach (object item in data) {
                Dictionary<string, object> entry = Obj(item);
                string slug = Get(entry, "id") as string;
                if (String.IsNullOrWhiteSpace(slug) || slug.Length > 256 || slug.Any(Char.IsControl) || !seen.Add(slug)) continue;
                models.Add(NativePreset(slug, models.Count));
            }
            if (CompanyCatalog()) foreach (string slug in CompanyModels)
                if (seen.Add(slug)) models.Add(NativePreset(slug, models.Count));
            return Utf8.GetBytes(Json().Serialize(new Dictionary<string, object> { { "models", models } }));
        }
        static bool Bool(Dictionary<string, object> value, string key) { object v = Get(value, key); if (!(v is bool)) throw new BrokerError(400, "invalid_field", key + " must be true or false."); return (bool)v; }
        static string Id() { return Guid.NewGuid().ToString("N"); }
        static string ObjectId(string value) { using (SHA256 sha = SHA256.Create()) return Convert.ToBase64String(sha.ComputeHash(Utf8.GetBytes(value))); }
        static string StoragePath(string path) {
            string full = Path.GetFullPath(path);
            if (full.StartsWith(@"\\?\", StringComparison.Ordinal)) return full;
            return full.StartsWith(@"\\", StringComparison.Ordinal) ? @"\\?\UNC\" + full.Substring(2) : @"\\?\" + full;
        }
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern uint GetFileAttributesW(string path);
        static void PlainPath(string path) {
            string current = Path.GetFullPath(path);
            while (!String.IsNullOrEmpty(current)) {
                string storage = StoragePath(current);
                uint attributes = GetFileAttributesW(storage);
                if (attributes == UInt32.MaxValue) {
                    int error = Marshal.GetLastWin32Error();
                    if (error != 2 && error != 3) throw new IOException("The local manager's storage could not be inspected.");
                } else if ((attributes & (uint)FileAttributes.ReparsePoint) != 0)
                    throw new IOException("The local manager's storage cannot use links.");
                string next = Path.GetDirectoryName(current); if (next == current) break; current = next;
            }
        }
        static FileSecurity PrivateAcl() {
            FileSecurity acl = new FileSecurity(); acl.SetAccessRuleProtection(true, false);
            acl.SetOwner(WindowsIdentity.GetCurrent().User);
            acl.AddAccessRule(new FileSystemAccessRule(WindowsIdentity.GetCurrent().User, FileSystemRights.FullControl, AccessControlType.Allow));
            acl.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null), FileSystemRights.FullControl, AccessControlType.Allow));
            return acl;
        }
        static void AtomicWrite(string path, byte[] bytes, bool privateFile) {
            PlainPath(path); path = StoragePath(path); Directory.CreateDirectory(Path.GetDirectoryName(path)); PlainPath(path);
            string temp = path + "." + Id() + ".tmp";
            try {
                using (FileStream f = privateFile ? new FileStream(temp, FileMode.CreateNew, FileSystemRights.Write, FileShare.None, 4096, FileOptions.None, PrivateAcl()) : new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { f.Write(bytes, 0, bytes.Length); f.Flush(true); }
                PlainPath(path);
                // File.Replace preserves the target ACL; restrict an existing target before
                // replacing its bytes so a stale broad ACL cannot expose a fresh token.
                if (privateFile && File.Exists(path)) File.SetAccessControl(path, PrivateAcl());
                if (File.Exists(path)) File.Replace(temp, path, null); else File.Move(temp, path);
            } finally { if (File.Exists(temp)) File.Delete(temp); }
        }
        static void Save() {
            byte[] clear = Utf8.GetBytes(Json().Serialize(State)), encrypted = null;
            try { if (clear.Length > 15000000) throw new IOException("Credential library is too large."); encrypted = ProtectedData.Protect(clear, null, DataProtectionScope.CurrentUser); AtomicWrite(Store, encrypted, true); }
            finally { Array.Clear(clear, 0, clear.Length); if (encrypted != null) Array.Clear(encrypted, 0, encrypted.Length); }
        }
        static void CacheObjectOwner(string index, string owner) {
            if (!ObjectOwners.ContainsKey(index)) ObjectOwnerOrder.Enqueue(index);
            ObjectOwners[index] = owner;
            // Evict only the memory cache. Durable records and legacy ownership
            // tombstones remain available for older conversations after restart.
            while (ObjectOwners.Count > 4096) ObjectOwners.Remove(ObjectOwnerOrder.Dequeue());
        }
        static string ObjectOwnerPath(string index) {
            string hash;
            using (SHA256 sha = SHA256.Create()) hash = BitConverter.ToString(sha.ComputeHash(Utf8.GetBytes(index))).Replace("-", "").ToLowerInvariant();
            return Path.Combine(Profile, "remote-object-owners", hash.Substring(0, 2), hash + ".dpapi");
        }
        static bool TryObjectOwner(string index, out string owner) {
            if (ObjectOwners.TryGetValue(index, out owner)) return true;
            byte[] clear = null;
            try {
                string path = StoragePath(ObjectOwnerPath(index)); PlainPath(path);
                if (File.Exists(path)) {
                    if (new FileInfo(path).Length > 65536) throw new IOException();
                    clear = ProtectedData.Unprotect(File.ReadAllBytes(path), null, DataProtectionScope.CurrentUser);
                    ObjectOwnerRecord record = Json().Deserialize<ObjectOwnerRecord>(Utf8.GetString(clear));
                    if (record == null || record.version != 1 || record.endpoint != Endpoint || record.index != index || String.IsNullOrEmpty(record.owner) || record.owner.Length > 256) throw new IOException();
                    owner = record.owner;
                } else if (!State.objects.TryGetValue(index, out owner)) {
                    // An explicit user declaration is reversible and never
                    // upgrades itself into provider-observed ownership.
                    return State.manualOpaqueBindings.TryGetValue(index, out owner);
                }
                CacheObjectOwner(index, owner); return true;
            } catch {
                throw new BrokerError(503, "remote_ownership_storage_failed", "Required remote-state ownership could not be read. No context was omitted or sent to another key. Check the profile storage and try again.");
            } finally { if (clear != null) Array.Clear(clear, 0, clear.Length); }
        }
        static bool IsKnownObjectOwner(string index) { string owner; return TryObjectOwner(index, out owner); }
        static void SaveObjectOwner(string index, string owner) {
            byte[] clear = null, encrypted = null;
            try {
                clear = Utf8.GetBytes(Json().Serialize(new ObjectOwnerRecord { endpoint = Endpoint, index = index, owner = owner }));
                encrypted = ProtectedData.Protect(clear, null, DataProtectionScope.CurrentUser);
                AtomicWrite(ObjectOwnerPath(index), encrypted, true);
                CacheObjectOwner(index, owner);
            } catch (Exception e) {
                if (TestHttp) Console.Error.WriteLine(e.GetType().Name + ": " + e.StackTrace);
                throw new BrokerError(503, "credential_storage_failed", "Required remote-state ownership could not be saved. The accepted response was not replayed.");
            } finally {
                if (clear != null) Array.Clear(clear, 0, clear.Length);
                if (encrypted != null) Array.Clear(encrypted, 0, encrypted.Length);
            }
        }
        static string[] ContextIndices(PendingOpaqueContext item) {
            return item.indices ?? (String.IsNullOrEmpty(item.index) ? new string[0] : new[] { item.index });
        }
        static string ContextReviewCode(PendingOpaqueContext item) { return item.id.Substring(0, Math.Min(8, item.id.Length)).ToUpperInvariant(); }
        static string RegisterPendingOpaque(string[] hashes, string model) {
            try {
            if (State.pendingOpaqueContexts == null) State.pendingOpaqueContexts = new List<PendingOpaqueContext>();
            DateTime cutoff = DateTime.UtcNow.AddDays(-30);
            State.pendingOpaqueContexts.RemoveAll(item => item == null || (item.createdUtc < cutoff && String.IsNullOrEmpty(item.boundIdentity)));
            string[] indices = hashes.Distinct().OrderBy(value => value, StringComparer.Ordinal).ToArray();
            PendingOpaqueContext pending = State.pendingOpaqueContexts.FirstOrDefault(item => item.model == model && ContextIndices(item).OrderBy(value => value, StringComparer.Ordinal).SequenceEqual(indices));
            if (pending != null) { Save(); return ContextReviewCode(pending); }
            if (State.pendingOpaqueContexts.Count >= 1000)
                throw new BrokerError(503, "pending_context_limit", "Too many unverified legacy context items are waiting for review. No conversation context was sent.");
            pending = new PendingOpaqueContext { id = Id(), indices = indices, model = model, createdUtc = DateTime.UtcNow };
            State.pendingOpaqueContexts.Add(pending);
            try { Save(); } catch { State.pendingOpaqueContexts.Remove(pending); throw; }
            return ContextReviewCode(pending);
            } catch (BrokerError) { throw; } catch {
                throw new BrokerError(503, "credential_storage_failed", "The pending context review could not be saved. Check profile storage and retry. No conversation context was sent.");
            }
        }
        static string ReadLegacy(string path, out string fingerprint) {
            fingerprint = null;
            path = StoragePath(path);
            PlainPath(path); if (!File.Exists(path)) return null;
            if (new FileInfo(path).Length > 131072) throw new IOException("Existing credential is too large.");
            string hex = File.ReadAllText(path, Utf8).Trim();
            fingerprint = ObjectId(hex);
            if (hex.Length < 2 || hex.Length % 2 != 0) throw new IOException("Existing credential is not valid.");
            byte[] cipher = new byte[hex.Length / 2], clear = null;
            try {
                for (int i = 0; i < cipher.Length; i++) cipher[i] = Byte.Parse(hex.Substring(i * 2, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                clear = ProtectedData.Unprotect(cipher, null, DataProtectionScope.CurrentUser);
                string key = new UnicodeEncoding(false, false, true).GetString(clear); ValidateSecret(key); return key;
            } finally { Array.Clear(cipher, 0, cipher.Length); if (clear != null) Array.Clear(clear, 0, clear.Length); }
        }
        static string LegacyPath() {
            string current = Path.Combine(Profile, "openai-api-key.dpapi");
            return File.Exists(StoragePath(current)) ? current : Path.Combine(Profile, "xingchi-key.dpapi");
        }
        static void CheckLegacyReplacement(bool explicitImport) {
            string fingerprint, legacy;
            try { legacy = ReadLegacy(LegacyPath(), out fingerprint); }
            catch {
                const string message = "The older launcher's saved key could not be read. Your saved API keys were kept. Use Manage API keys to replace the intended key.";
                if (State.legacyNotice != message) { State.legacyNotice = message; Save(); }
                return;
            }
            if (!State.legacyTrackingInitialized && !explicitImport) {
                // Earlier 1.1.7 libraries have no trustworthy baseline. A stale
                // legacy file must not undo a later replacement made in the app.
                State.legacyTrackingInitialized = true; State.legacyFingerprint = fingerprint;
                KeyRecord migrated = State.keys.Find(k => k.id == State.migratedId);
                if (legacy != null && (migrated == null || migrated.secret != legacy))
                    State.legacyNotice = "The older launcher's saved key differs from this key library. No key was overwritten. Use Manage API keys to review or replace the intended key.";
                Save(); return;
            }
            if (legacy == null || (!explicitImport && fingerprint == State.legacyFingerprint)) return;
            State.legacyTrackingInitialized = true; State.legacyFingerprint = fingerprint;
            KeyRecord current = State.keys.Find(k => k.id == State.migratedId);
            State.legacyNotice = null;
            if (current == null) {
                State.legacyNotice = "The older launcher saved a key, but its original migrated key is no longer in this library. No key was restored or made Primary. Use Manage API keys to add or choose the intended key.";
            } else if (State.keys.Any(k => k.id != current.id && k.secret == legacy)) {
                State.legacyNotice = "The key entered in the older launcher is already saved as another key. No duplicate was added and no assignment changed. Use Manage API keys to choose the saved key as Primary.";
            } else {
                if (current.secret != legacy) { current.secret = legacy; current.revision = Id(); current.catalogModels = null; }
                current.invalid = false; current.deniedModels.Clear();
                State.legacyNotice = "The older launcher updated the original migrated key for every model using it. Primary, Fallback, and On/Off assignments were kept. Review it in Manage API keys.";
            }
            Save();
        }
        static void Load() {
            PlainPath(Store); Directory.CreateDirectory(StoragePath(Profile));
            string storage = StoragePath(Store);
            if (File.Exists(storage)) {
                if (new FileInfo(storage).Length > 16777216) throw new IOException("Credential library is too large.");
                byte[] clear = ProtectedData.Unprotect(File.ReadAllBytes(storage), null, DataProtectionScope.CurrentUser);
                try { State = Json().Deserialize<Library>(Utf8.GetString(clear)); } finally { Array.Clear(clear, 0, clear.Length); }
                if (State == null || State.version != 1 || State.endpoint != Endpoint || State.keys == null || State.pools == null || State.objects == null)
                    throw new IOException("Credential library belongs to a different provider or is invalid. It was not overwritten.");
                if (State.pendingOpaqueContexts == null) State.pendingOpaqueContexts = new List<PendingOpaqueContext>();
                if (State.manualOpaqueBindings == null) State.manualOpaqueBindings = new Dictionary<string, string>();
                foreach (KeyRecord k in State.keys) { ValidateSecret(k.secret); if ((k.endpoint != Endpoint && (!DetectProviders || Provider(k.endpoint) == null)) || k.deniedModels == null || (k.catalogModels != null && k.catalogModels.Any(m => String.IsNullOrWhiteSpace(m) || m.Length > 256 || m.Any(Char.IsControl)))) throw new IOException("Credential provider mismatch."); }
                ObjectOwners.Clear(); ObjectOwnerOrder.Clear();
                CheckLegacyReplacement(false);
                return;
            }
            State = new Library { endpoint = Endpoint, legacyTrackingInitialized = true };
            string fingerprint = null, legacy = null;
            try { legacy = ReadLegacy(LegacyPath(), out fingerprint); }
            catch { State.legacyNotice = "The older launcher's saved key could not be read. Use Manage API keys to add a key. The legacy file was not overwritten."; }
            State.legacyFingerprint = fingerprint;
            if (legacy != null) {
                KeyRecord key = new KeyRecord { id = Id(), name = "Primary key", secret = legacy, endpoint = Endpoint };
                State.keys.Add(key); State.migratedId = key.id; State.initialSetupComplete = true;
            }
            if (!String.IsNullOrEmpty(DefaultModel)) EnsurePool(DefaultModel);
            Save();
        }
        static Pool EnsurePool(string model) {
            Pool p;
            if (!State.pools.TryGetValue(model, out p)) {
                p = new Pool { model = model };
                // Initialize only new pools from credentials whose catalogs list this model.
                // Existing assignments are never silently repaired or promoted.
                if (DetectProviders) {
                    foreach (KeyRecord key in State.keys.Where(k => k.catalogModels != null && k.catalogModels.Contains(model))) {
                        p.assignments.Add(new Assignment { id = key.id });
                        if (p.primaryId == null) p.primaryId = key.id; else p.fallbackIds.Add(key.id);
                    }
                }
                KeyRecord migrated = State.keys.Find(k => k.id == State.migratedId);
                if (p.primaryId == null && migrated != null &&
                    (!DetectProviders || migrated.catalogModels == null || migrated.catalogModels.Contains(model))) {
                    p.primaryId = migrated.id; p.assignments.Add(new Assignment { id = migrated.id });
                }
                State.pools.Add(model, p);
            }
            return p;
        }
        static KeyRecord Key(string id) { KeyRecord k = State.keys.Find(x => x.id == id); if (k == null) throw new BrokerError(404, "key_not_found", "The saved key no longer exists."); return k; }
        static Assignment Assigned(Pool p, string id) { Assignment a = p.assignments.Find(x => x.id == id); if (a == null) throw new BrokerError(400, "not_assigned", "Assign the key to this model first."); return a; }
        static void ValidateSecret(string key) {
            if (String.IsNullOrEmpty(key) || key.Length > 8192 || key.Any(c => Char.IsWhiteSpace(c) || Char.IsControl(c) || c > 126))
                throw new BrokerError(400, "invalid_key", "Enter a nonempty API key without spaces or control characters.");
        }
        static ProviderDefinition Provider(string endpoint) { return Providers.FirstOrDefault(p => p.endpoint == endpoint); }
        static string ProviderName(string endpoint) { ProviderDefinition p = Provider(endpoint); return p == null ? "Configured provider" : p.name; }
        static string[] CatalogModels(byte[] bytes, string secret) {
            Dictionary<string, object> catalog = ParseJson(bytes);
            object[] entries = Get(catalog, "data") as object[];
            bool native = false;
            if (entries == null) { entries = Get(catalog, "models") as object[]; native = true; }
            if (entries == null || entries.Length > 2000) throw new InvalidOperationException("Invalid model catalog.");
            string[] models = entries.Select(item => Get(Obj(item), native ? "slug" : "id") as string)
                .Where(id => !String.IsNullOrWhiteSpace(id) && id.Length <= 256 && !id.Any(Char.IsControl)).Distinct(StringComparer.Ordinal).ToArray();
            lock (Gate) if (models.Any(id => (!String.IsNullOrEmpty(secret) && id.Contains(secret)) || (State != null && State.keys.Any(key => id.Contains(key.secret))))) throw new InvalidOperationException("Unsafe model catalog.");
            if (models.Sum(id => Utf8.GetByteCount(id)) > 131072) throw new InvalidOperationException("Model catalog is too large.");
            return models;
        }
        static CatalogProbe ProbeCatalog(ProviderDefinition provider, string secret, Request client) {
            CatalogProbe result = new CatalogProbe { provider = provider };
            KeyRecord key = new KeyRecord { secret = secret, endpoint = provider.endpoint };
            HttpWebRequest h = Upstream("/models", "GET", key, false, true);
            h.Timeout = DetectionMilliseconds; h.ReadWriteTimeout = DetectionMilliseconds;
            h.UserAgent = "Cube-GPT/1.1.9"; h.Accept = "application/json";
            bool finished = false;
            DateTime deadline = DateTime.UtcNow.AddMilliseconds(DetectionMilliseconds);
            Thread cancellation = new Thread(() => {
                while (!Volatile.Read(ref finished)) {
                    if (client.Closed || DateTime.UtcNow >= deadline) { h.Abort(); return; }
                    Thread.Sleep(25);
                }
            }) { IsBackground = true };
            cancellation.Start();
            try {
                HttpWebResponse response;
                try { response = (HttpWebResponse)h.GetResponse(); }
                catch (WebException e) { response = e.Response as HttpWebResponse; if (response == null) { result.failed = true; return result; } }
                using (response) {
                    int status = (int)response.StatusCode;
                    if (status == 401 || status == 403) result.rejected = true;
                    else if (status != 200) result.failed = true;
                    else result.models = CatalogModels(ReadLimited(response.GetResponseStream(), 4194304), secret);
                }
            } catch { result.failed = true; }
            finally { Volatile.Write(ref finished, true); h.Abort(); cancellation.Join(100); }
            return result;
        }
        static CatalogProbe DetectCredential(Dictionary<string, object> d, Request client) {
            if (!Bool(d, "detectConsent")) throw new BrokerError(400, "provider_consent_required", "Confirm sending this key to the listed providers' model catalogs before detecting it.");
            string secret = Required(d, "key"); ValidateSecret(secret);
            CatalogProbe[] probes = new CatalogProbe[Providers.Length];
            Thread[] workers = Providers.Select((provider, i) => new Thread(() => { probes[i] = ProbeCatalog(provider, secret, client); }) { IsBackground = true }).ToArray();
            foreach (Thread worker in workers) worker.Start();
            foreach (Thread worker in workers) worker.Join();
            if (client.Closed) throw new BrokerError(499, "cancelled", "Provider detection cancelled. Saved credentials were not changed.");
            CatalogProbe[] matches = probes.Where(p => p.models != null && !p.failed).ToArray();
            if (matches.Length > 1) throw new BrokerError(409, "provider_ambiguous", "More than one supported provider accepted this key. Saved credentials were not changed.");
            if (probes.Any(p => p.failed)) throw new BrokerError(502, "provider_detection_incomplete", "A provider catalog could not be checked within the time limit. Detection is incomplete; saved credentials were not changed. Try again later.");
            if (matches.Length == 0) throw new BrokerError(400, "provider_not_identified", "None of the supported provider catalogs accepted this key. Saved credentials were not changed.");
            return matches[0];
        }
        static object ProviderPicker(bool native) {
            lock (Gate) {
                string[] models = State.keys.Where(k => !k.invalid && k.catalogModels != null).SelectMany(k => k.catalogModels).Distinct(StringComparer.Ordinal).ToArray();
                if (!native) return new { data = models.Select(id => new { id = id, @object = "model" }).ToArray() };
                LoadNativeCatalogDefaults();
                return new { models = models.Select((id, priority) => NativePreset(id, priority)).ToArray() };
            }
        }
        static string Name(string name) { if (String.IsNullOrWhiteSpace(name) || name.Length > 80 || name.Any(Char.IsControl)) throw new BrokerError(400, "invalid_name", "Use a key name between 1 and 80 characters."); return name.Trim(); }
        static string Model(Dictionary<string, object> d) { string m = Str(Get(d, "model")) ?? DefaultModel; if (String.IsNullOrWhiteSpace(m) || m.Length > 256 || m.Any(Char.IsControl)) throw new BrokerError(400, "invalid_model", "Select a model before configuring its API keys or sending this request."); return m; }
        static DateTime Cooling(string key, string model) {
            DateTime until = DateTime.MinValue, d;
            string endpoint = Key(key).endpoint;
            foreach (string scope in new[] { "endpoint:" + endpoint, "key:" + key, "model:" + endpoint + ":" + model, "key-model:" + key + ":" + model })
                if (Cooldowns.TryGetValue(scope, out d) && d > until) until = d;
            return until;
        }
        static string Health(KeyRecord k, string model, Assignment a) {
            if (a != null && !a.enabled) return "Off";
            if (k.invalid) return "Needs attention";
            if (k.deniedModels.ContainsKey(model)) return "Unavailable for this model";
            if (Cooling(k.id, model) > DateTime.UtcNow) return "Cooling down";
            int n; if (Inflight.TryGetValue(k.id, out n) && n > 0) return "In use";
            return "Ready";
        }
        static object Snapshot(string model) {
            Pool p = EnsurePool(model);
            return new {
                endpoint = Endpoint,
                detectProviders = DetectProviders,
                providers = DetectProviders ? Providers.Select(provider => new { provider.name, provider.endpoint }).ToArray() : null,
                availableModels = State.keys.Where(k => !k.invalid && k.catalogModels != null).SelectMany(k => k.catalogModels).Distinct(StringComparer.Ordinal).ToArray(),
                keys = State.keys.Select(k => new { k.id, k.name, revision = k.revision, endpoint = k.endpoint, provider = ProviderName(k.endpoint), catalogModels = k.catalogModels, masked = "••••" + k.secret.Substring(Math.Max(0, k.secret.Length - 4)), models = State.pools.Values.Where(v => v.assignments.Any(a => a.id == k.id)).Select(v => v.model).ToArray(), status = Health(k, model, p.assignments.Find(a => a.id == k.id)) }).ToArray(),
                pool = new { p.model, p.primaryId, fallbackIds = p.fallbackIds.ToArray(), p.automaticFallback, p.parallelKeys, assignments = p.assignments.Select(a => new { a.id, a.enabled }).ToArray() },
                requests = Requests.Values.Select(r => new { requestId = r.id, r.model, r.status, keyId = r.keyId, canCancel = !r.cancelled, canRetry = !r.cancelled && r.status == "Capacity recovery timed out", message = r.status == "Capacity recovery timed out" ? "The 60-second capacity deadline ended. Your message and attachments are still waiting here." : null }).ToArray(),
                pendingOpaqueContexts = (State.pendingOpaqueContexts ?? new List<PendingOpaqueContext>()).Where(item => item != null && item.model == model && (ContextIndices(item).Any(index => !IsKnownObjectOwner(index)) || ContextIndices(item).Any(index => State.manualOpaqueBindings.ContainsKey(index)))).Select(item => new { id = item.id, model = item.model, reviewCode = ContextReviewCode(item), itemCount = ContextIndices(item).Length, userDeclared = !String.IsNullOrEmpty(item.boundIdentity) }).ToArray(),
                status = Notices.ContainsKey(model) && Notices[model].Item2 > DateTime.UtcNow ? Notices[model].Item1 : State.legacyNotice ?? "Ready"
            };
        }
        static object Admin(Dictionary<string, object> d, Request client) {
            string op = Required(d, "op");
            if (op == "discover") return Discover(Required(d, "id"), client, Str(Get(d, "model")) ?? DefaultModel ?? "");
            if (op == "owner") { SetOwner(Convert.ToInt32(Get(d, "pid"), CultureInfo.InvariantCulture)); return new { status = "Owner set" }; }
            if (op == "shutdown") { new Thread(() => { Thread.Sleep(200); Environment.Exit(0); }) { IsBackground = true }.Start(); return new { status = "Stopping" }; }
            string model = Model(d);
            CatalogProbe detected = null; string expectedRevision = null;
            if (DetectProviders && (op == "add" || op == "replace")) {
                // Probe without holding the library lock. A failed or ambiguous
                // probe cannot create a pool, change a key, or alter assignments.
                if (op == "replace") {
                    if (!Bool(d, "confirm")) throw new BrokerError(400, "confirmation_required", "Replacing this credential affects every assigned model.");
                    lock (Gate) expectedRevision = Key(Required(d, "id")).revision;
                } else Name(Required(d, "name"));
                detected = DetectCredential(d, client);
            }
            lock (Gate) {
                Library previous = Json().Deserialize<Library>(Json().Serialize(State));
                try {
                Pool p = EnsurePool(model); string id = Str(Get(d, "id"));
                switch (op) {
                    case "state": if (!previous.pools.ContainsKey(model)) Save(); return Snapshot(model);
                    case "claim-context": {
                        if (!Bool(d, "confirm")) throw new BrokerError(400, "confirmation_required", "Confirm that this credential was used by the original conversation before binding its encrypted context.");
                        string contextId = Required(d, "contextId"), keyId = Required(d, "keyId");
                        PendingOpaqueContext context = (State.pendingOpaqueContexts ?? new List<PendingOpaqueContext>()).FirstOrDefault(item => item != null && item.id == contextId && item.model == model);
                        if (context == null) throw new BrokerError(404, "legacy_context_not_found", "This unverified context is no longer waiting for review. Refresh the key manager.");
                        if (!p.assignments.Any(a => a.id == keyId)) throw new BrokerError(400, "context_key_not_assigned", "Assign the original key to this model before binding its conversation context.");
                        KeyRecord original = Key(keyId); string identity = original.id + "@" + original.revision, priorOwner;
                        if (Required(d, "expectedRevision") != original.revision) throw new BrokerError(409, "credential_changed", "This credential was replaced while you reviewed it. Refresh and confirm the original credential again.");
                        foreach (string index in ContextIndices(context))
                            if (TryObjectOwner(index, out priorOwner) && priorOwner != identity) throw new BrokerError(409, "context_owner_conflict", "This encrypted context is already bound to a different credential. It was not changed.");
                        foreach (string index in ContextIndices(context)) if (!IsKnownObjectOwner(index)) State.manualOpaqueBindings[index] = identity;
                        context.boundIdentity = identity;
                        break;
                    }
                    case "release-context": {
                        if (!Bool(d, "confirm")) throw new BrokerError(400, "confirmation_required", "Confirm removal of the user-declared binding. Provider-observed ownership is retained.");
                        string contextId = Required(d, "contextId");
                        PendingOpaqueContext context = State.pendingOpaqueContexts.FirstOrDefault(item => item != null && item.id == contextId && item.model == model);
                        if (context == null) throw new BrokerError(404, "legacy_context_not_found", "This context review is no longer available. Refresh the key manager.");
                        foreach (string index in ContextIndices(context)) {
                            string identity;
                            if (State.manualOpaqueBindings.TryGetValue(index, out identity) && identity == context.boundIdentity) State.manualOpaqueBindings.Remove(index);
                        }
                        foreach (PendingOpaqueContext other in State.pendingOpaqueContexts)
                            if (!ContextIndices(other).Any(index => State.manualOpaqueBindings.ContainsKey(index))) other.boundIdentity = null;
                        break;
                    }
                    case "add": {
                        if (State.keys.Count >= 100) throw new BrokerError(400, "key_limit", "The local key library is limited to 100 entries.");
                        string secret = Required(d, "key"); ValidateSecret(secret);
                        if (State.keys.Any(k => k.secret == secret)) throw new BrokerError(400, "duplicate_key", "This credential is already saved. Assign the existing key instead.");
                        KeyRecord key = new KeyRecord { id = Id(), name = Name(Required(d, "name")), secret = secret, endpoint = detected == null ? Endpoint : detected.provider.endpoint, catalogModels = detected == null ? null : detected.models };
                        State.keys.Add(key);
                        bool supportsModel = key.catalogModels == null || key.catalogModels.Contains(model);
                        if (supportsModel) p.assignments.Add(new Assignment { id = key.id });
                        // The first key of an empty new installation is explicitly added as Primary.
                        if (supportsModel) {
                            if (!State.initialSetupComplete && State.keys.Count == 1 && p.assignments.Count == 1 && p.primaryId == null && p.fallbackIds.Count == 0) p.primaryId = key.id;
                            else p.fallbackIds.Add(key.id);
                        }
                        State.initialSetupComplete = true;
                        break;
                    }
                    case "rename": Key(id).name = Name(Required(d, "name")); break;
                    case "replace": {
                        if (!Bool(d, "confirm")) throw new BrokerError(400, "confirmation_required", "Replacing this credential affects every assigned model.");
                        string secret = Required(d, "key"); ValidateSecret(secret);
                        if (State.keys.Any(k => k.id != id && k.secret == secret)) throw new BrokerError(400, "duplicate_key", "This credential is already saved.");
                        KeyRecord replaced = Key(id);
                        if (detected != null && (replaced.revision != expectedRevision || replaced.endpoint != detected.provider.endpoint)) throw new BrokerError(409, "replacement_provider_mismatch", "The detected provider does not match the saved credential, or the credential changed during detection. Add the other provider as a separate key. The saved key was not changed.");
                        replaced.secret = secret; replaced.revision = Id(); replaced.invalid = false; replaced.deniedModels.Clear(); replaced.catalogModels = detected == null ? null : detected.models;
                        break;
                    }
                    case "assign": Key(id); if (!p.assignments.Any(a => a.id == id)) { p.assignments.Add(new Assignment { id = id }); p.fallbackIds.Add(id); } break;
                    case "enable": Assigned(p, id).enabled = Bool(d, "enabled"); break;
                    case "primary": {
                        Assigned(p, id); string old = p.primaryId; p.fallbackIds.Remove(id); p.primaryId = id;
                        if (old != null && old != id && p.assignments.Any(a => a.id == old) && !p.fallbackIds.Contains(old)) p.fallbackIds.Insert(0, old);
                        break;
                    }
                    case "order": {
                        object[] raw = Get(d, "ids") as object[]; if (raw == null) throw new BrokerError(400, "invalid_order", "Provide the complete Fallback order.");
                        List<string> ids = raw.Select(Str).ToList();
                        if (ids.Distinct().Count() != ids.Count || ids.Count != p.fallbackIds.Count || ids.Any(x => !p.fallbackIds.Contains(x))) throw new BrokerError(400, "invalid_order", "Provide every assigned Fallback exactly once.");
                        p.fallbackIds = ids; break;
                    }
                    case "remove": Assigned(p, id); p.assignments.RemoveAll(a => a.id == id); p.fallbackIds.Remove(id); if (p.primaryId == id) p.primaryId = null; break;
                    case "delete": {
                        if (!Bool(d, "confirm")) throw new BrokerError(400, "confirmation_required", "Deleting a saved key removes it from every assigned model; it does not revoke it at the provider.");
                        Key(id); State.keys.RemoveAll(k => k.id == id);
                        foreach (Pool pool in State.pools.Values) { pool.assignments.RemoveAll(a => a.id == id); pool.fallbackIds.Remove(id); if (pool.primaryId == id) pool.primaryId = null; }
                        if (State.migratedId == id) State.migratedId = null;
                        // Keep hashed remote-object ownership tombstones after deletion so an old
                        // object cannot be silently retried with an unrelated replacement key.
                        break;
                    }
                    case "fallback": p.automaticFallback = Bool(d, "enabled"); break;
                    case "parallel": p.parallelKeys = Bool(d, "enabled"); break;
                    case "cancel": {
                        Pending r; if (Requests.TryGetValue(Required(d, "requestId"), out r)) r.cancelled = true;
                        Monitor.PulseAll(Gate); return Snapshot(model);
                    }
                    case "retry": {
                        Pending r;
                        if (!Requests.TryGetValue(Required(d, "requestId"), out r) || r.cancelled || r.retryRequested || r.status != "Capacity recovery timed out")
                            throw new BrokerError(409, "request_not_retryable", "This request is no longer waiting at the capacity deadline.");
                        r.retryRequested = true;
                        Monitor.PulseAll(Gate);
                        return Snapshot(model);
                    }
                    case "owner": SetOwner(Convert.ToInt32(Get(d, "pid"), CultureInfo.InvariantCulture)); return Snapshot(model);
                    case "shutdown": new Thread(() => { Thread.Sleep(200); Environment.Exit(0); }) { IsBackground = true }.Start(); return new { status = "Stopping" };
                    default: throw new BrokerError(400, "unknown_operation", "Unsupported key management operation.");
                }
                State.legacyNotice = null;
                if (Utf8.GetByteCount(Json().Serialize(Snapshot(model))) > 786432) throw new BrokerError(400, "key_library_limit", "The model catalogs and key assignments exceed the local manager limit. No key settings were changed.");
                Save(); Monitor.PulseAll(Gate); return Snapshot(model);
                } catch (BrokerError) { State = previous; throw; }
                catch {
                    State = previous;
                    throw new BrokerError(503, "credential_storage_failed", "The key settings could not be saved. No credential or assignment change was applied. Check the profile storage and try again.");
                }
            }
        }
        static HttpWebRequest Upstream(string path, string method, KeyRecord key, bool nativeCatalog = false, bool credentialProbe = false) {
            string endpoint = key.endpoint;
            Uri uri = new Uri(endpoint + path);
            if (nativeCatalog) {
                // Destination comes only from the startup profile. Preserve its
                // escaped query and append the native runtime's query additions.
                // Explicit cross-origin catalogs used provider auth in the native
                // runtime too; never send the local session capability upstream.
                int query = path.IndexOf('?');
                string addition = query < 0 ? "" : path.Substring(query + 1);
                Uri catalog = endpoint == Endpoint ? ModelCatalog : new Uri(endpoint + "/models");
                string target = catalog.AbsoluteUri;
                if (addition.Length > 0) target += (catalog.Query.Length > 0 ? "&" : "?") + addition;
                uri = new Uri(target);
            } else if (uri.GetLeftPart(UriPartial.Authority) != new Uri(endpoint).GetLeftPart(UriPartial.Authority)) throw new BrokerError(400, "invalid_destination", "Provider destination mismatch.");
            HttpWebRequest h = (HttpWebRequest)WebRequest.Create(uri);
            h.Method = method; h.AllowAutoRedirect = false; h.Proxy = null; h.KeepAlive = true;
            // Native stream_idle_timeout_ms remains authoritative. The existing
            // cancellation/disconnect watcher aborts blocked network operations.
            h.Timeout = credentialProbe ? 600000 : Timeout.Infinite; h.ReadWriteTimeout = credentialProbe ? 600000 : Timeout.Infinite; h.AllowWriteStreamBuffering = false;
            h.AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate;
            h.Headers[HttpRequestHeader.Authorization] = "Bearer " + key.secret;
            ProviderDefinition provider = Provider(endpoint);
            if (provider != null && !String.IsNullOrEmpty(provider.actorHeader)) h.Headers["x-openai-actor-authorization"] = provider.actorHeader;
            return h;
        }
        static object Discover(string id, Request client, string model) {
            lock (Gate) Key(id);
            Pending pending = new Pending { id = Id(), model = model, pinned = id, libraryScope = true, credentialProbe = true, sequence = Interlocked.Increment(ref Sequence) };
            lock (Gate) Requests.Add(pending.id, pending);
            try {
                while (true) {
                    KeyRecord key = Allocate(pending, client, id);
                    HttpWebRequest h = Upstream("/models", "GET", key, false, true);
                    h.UserAgent = "Cube-GPT/1.1.8"; h.Accept = "application/json";
                    bool finished = false;
                    Thread cancel = new Thread(() => {
                        while (!Volatile.Read(ref finished)) {
                            bool aborted; lock (Gate) aborted = pending.cancelled || (pending.deadline.HasValue && DateTime.UtcNow >= pending.deadline.Value);
                            if (aborted || client.Closed) { h.Abort(); return; }
                            Thread.Sleep(50);
                        }
                    }); cancel.IsBackground = true; cancel.Start();
                    try {
                        HttpWebResponse response;
                        try { response = (HttpWebResponse)h.GetResponse(); }
                        catch (WebException error) {
                            response = error.Response as HttpWebResponse;
                            if (response == null) throw new BrokerError(pending.cancelled || client.Closed ? 499 : 502, "discovery_failed", "Could not validate or list models for this credential. No model execution was attempted.");
                        }
                        using (response) {
                            int status = (int)response.StatusCode;
                            if (status >= 300) {
                                byte[] errorBytes = ReadLimited(response.GetResponseStream(), 16777216);
                                string scope = CapacityScope(response, errorBytes, key);
                                if (scope != null) {
                                    lock (Gate) { if (!pending.deadline.HasValue) pending.deadline = DateTime.UtcNow.AddSeconds(RecoverySeconds); pending.rejected.Add(key.id); }
                                    Cooldown(scope == "credential-model" ? "credential" : scope == "model" ? "endpoint" : scope, id, "", response.Headers["Retry-After"], key.endpoint);
                                    continue;
                                }
                                if (status == 401) lock (Gate) { KeyRecord current = State.keys.Find(k => k.id == id); if (current != null && current.revision == key.revision) { current.invalid = true; Save(); } }
                                throw new BrokerError(status == 401 || status == 403 ? status : 502, "discovery_failed", status == 403 ? "This credential cannot list models. Model execution permission has not been determined." : "Could not validate or list models for this credential. No model execution was attempted.");
                            }
                            lock (Gate) { pending.status = "Response accepted"; pending.deadline = null; }
                            byte[] bytes = ReadLimited(response.GetResponseStream(), 16777216);
                            Dictionary<string, object> result = Obj(Json().DeserializeObject(Utf8.GetString(bytes)));
                            object[] data = Get(result, "data") as object[];
                            string[] catalogModels = CatalogModels(bytes, key.secret);
                            lock (Gate) {
                                KeyRecord current = State.keys.Find(k => k.id == id);
                                if (current == null || current.revision != key.revision) throw new BrokerError(409, "credential_changed", "This credential changed while model discovery was running. Check the current saved key again.");
                                string[] previousModels = current.catalogModels; bool previousInvalid = current.invalid;
                                current.invalid = false; current.catalogModels = catalogModels;
                                try { if (Utf8.GetByteCount(Json().Serialize(Snapshot(model))) > 786432) throw new BrokerError(400, "key_library_limit", "The model catalog exceeds the key manager limit. Saved keys were not changed."); Save(); } catch { current.catalogModels = previousModels; current.invalid = previousInvalid; throw; }
                            }
                            return new { models = catalogModels, credentialValid = true, canListModels = true, modelExecutionVerified = false };
                        }
                    } finally { Volatile.Write(ref finished, true); h.Abort(); Release(key.id); }
                }
            } finally {
                lock (Gate) { Queue.Remove(pending); Requests.Remove(pending.id); Monitor.PulseAll(Gate); }
            }
        }
        static string[] Candidates(Pool p) {
            List<string> ids = new List<string>(); if (p.primaryId != null) ids.Add(p.primaryId);
            if (p.automaticFallback) ids.AddRange(p.fallbackIds);
            return ids.Where(id => p.assignments.Any(a => a.id == id && a.enabled)).Distinct().ToArray();
        }
        static string[] RequestCandidates(Pending pending) {
            if (!pending.libraryScope) {
                string[] executionIds = Candidates(EnsurePool(pending.model));
                string anchor = pending.initialEndpoint ?? (pending.pinned != null ? Key(pending.pinned).endpoint : executionIds.Length == 0 ? null : Key(executionIds[0]).endpoint);
                return executionIds.Where(id => {
                KeyRecord key = Key(id);
                return (!DetectProviders || key.catalogModels == null || key.catalogModels.Contains(pending.model)) &&
                    (key.endpoint == anchor || pending.portableGeneration);
                }).ToArray();
            }
            if (pending.credentialProbe) return State.keys.Any(key => key.id == pending.pinned) ? new[] { pending.pinned } : new string[0];
            // Catalog discovery configures model pools, so it cannot depend on
            // an existing pool, its enabled assignments, or execution permission.
            // Prefer its configured Primary when present, then stable library
            // order. This is metadata access, never model execution or rotation.
            List<string> ids = new List<string>(); Pool configured;
            if (!String.IsNullOrEmpty(DefaultModel) && State.pools.TryGetValue(DefaultModel, out configured) && configured.primaryId != null) ids.Add(configured.primaryId);
            ids.AddRange(State.keys.Select(key => key.id));
            return ids.Where(id => State.keys.Any(key => key.id == id)).Distinct().ToArray();
        }
        static DateTime RequestCooling(Pending pending, string id) {
            if (!pending.libraryScope) return Cooling(id, pending.model);
            DateTime until = DateTime.MinValue, value;
            foreach (string scope in new[] { "endpoint:" + Key(id).endpoint, "key:" + id })
                if (Cooldowns.TryGetValue(scope, out value) && value > until) until = value;
            return until;
        }
        static string MultipartModel(Request client) {
            string type = GetHeader(client, "Content-Type");
            string boundary = MultipartBoundary(type);
            if (!Regex.IsMatch(boundary, @"^[0-9A-Za-z'()+_,./:=? -]{1,70}$") || boundary.EndsWith(" "))
                throw new BrokerError(400, "invalid_multipart", "The multipart boundary is unsupported.");
            // ASCII projection retains offsets; only real boundary-delimited part headers are inspected.
            string text = Encoding.ASCII.GetString(client.body), model = null;
            MatchCollection delimiters = Regex.Matches(text, @"(?:^|\r\n)--" + Regex.Escape(boundary) + @"(--)?[ \t]*(?:\r\n|$)");
            if (delimiters.Count < 2 || delimiters[delimiters.Count - 1].Groups[1].Value != "--")
                throw new BrokerError(400, "invalid_multipart", "The multipart body is incomplete.");
            for (int i = 0; i < delimiters.Count - 1; i++) {
                Match part = delimiters[i];
                if (part.Groups[1].Value == "--") throw new BrokerError(400, "invalid_multipart", "Unexpected multipart closing boundary.");
                int start = part.Index + part.Length, end = delimiters[i + 1].Index;
                int headersEnd = text.IndexOf("\r\n\r\n", start, StringComparison.Ordinal);
                if (headersEnd < start || headersEnd >= end || headersEnd - start > 16384)
                    throw new BrokerError(400, "invalid_multipart", "The multipart part headers are invalid.");
                string headers = text.Substring(start, headersEnd - start);
                MatchCollection dispositions = Regex.Matches(headers, @"(?:^|\r\n)Content-Disposition:[ \t]*([^\r\n]*)(?:\r\n|$)", RegexOptions.IgnoreCase);
                if (dispositions.Count == 0) continue;
                if (dispositions.Count != 1) throw new BrokerError(400, "invalid_multipart", "A multipart part has ambiguous content disposition.");
                string field = MultipartFieldName(dispositions[0].Groups[1].Value);
                if (field != "model") continue;
                int valueStart = headersEnd + 4;
                if (model != null || end - valueStart < 1 || end - valueStart > 256)
                    throw new BrokerError(400, "invalid_model", "Provide exactly one model form field.");
                model = text.Substring(valueStart, end - valueStart);
            }
            return model;
        }
        static string MultipartBoundary(string contentType) {
            int i = 0;
            while (i < contentType.Length && (contentType[i] == ' ' || contentType[i] == '\t')) i++;
            int mediaStart = i;
            while (i < contentType.Length && contentType[i] != ';' && contentType[i] != ' ' && contentType[i] != '\t') i++;
            if (!String.Equals(contentType.Substring(mediaStart, i - mediaStart), "multipart/form-data", StringComparison.OrdinalIgnoreCase))
                throw new BrokerError(400, "invalid_multipart", "A multipart/form-data content type is required.");
            int boundaries = 0; string boundary = null;
            while (i < contentType.Length) {
                while (i < contentType.Length && (contentType[i] == ' ' || contentType[i] == '\t')) i++;
                if (i == contentType.Length) break;
                if (contentType[i++] != ';') throw new BrokerError(400, "invalid_multipart", "The multipart content type is invalid.");
                while (i < contentType.Length && (contentType[i] == ' ' || contentType[i] == '\t')) i++;
                int keyStart = i;
                while (i < contentType.Length && IsMimeTokenChar(contentType[i])) i++;
                if (i == keyStart) throw new BrokerError(400, "invalid_multipart", "The multipart content type is invalid.");
                string key = contentType.Substring(keyStart, i - keyStart);
                while (i < contentType.Length && (contentType[i] == ' ' || contentType[i] == '\t')) i++;
                if (i == contentType.Length || contentType[i++] != '=') throw new BrokerError(400, "invalid_multipart", "The multipart content type is invalid.");
                while (i < contentType.Length && (contentType[i] == ' ' || contentType[i] == '\t')) i++;
                StringBuilder value = new StringBuilder();
                if (i < contentType.Length && contentType[i] == '"') {
                    i++; bool closed = false;
                    while (i < contentType.Length) {
                        char c = contentType[i++];
                        if (c == '"') { closed = true; break; }
                        if (c == '\\') {
                            if (i == contentType.Length || contentType[i] == '\r' || contentType[i] == '\n') throw new BrokerError(400, "invalid_multipart", "The multipart content type is invalid.");
                            c = contentType[i++];
                        }
                        if (c == '\r' || c == '\n' || c == '\0') throw new BrokerError(400, "invalid_multipart", "The multipart content type is invalid.");
                        value.Append(c);
                    }
                    if (!closed) throw new BrokerError(400, "invalid_multipart", "The multipart content type is invalid.");
                } else {
                    int valueStart = i;
                    while (i < contentType.Length && IsMimeTokenChar(contentType[i])) i++;
                    if (i == valueStart) throw new BrokerError(400, "invalid_multipart", "The multipart content type is invalid.");
                    value.Append(contentType, valueStart, i - valueStart);
                }
                while (i < contentType.Length && (contentType[i] == ' ' || contentType[i] == '\t')) i++;
                if (i < contentType.Length && contentType[i] != ';') throw new BrokerError(400, "invalid_multipart", "The multipart content type is invalid.");
                if (String.Equals(key, "boundary", StringComparison.OrdinalIgnoreCase)) { boundaries++; boundary = value.ToString(); }
            }
            if (boundaries != 1 || String.IsNullOrEmpty(boundary)) throw new BrokerError(400, "invalid_multipart", "Exactly one valid multipart boundary is required.");
            return boundary;
        }
        static bool IsMimeTokenChar(char c) {
            return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || "!#$%&'*+-.^_|~".IndexOf(c) >= 0 || (int)c == 96;
        }
        static string MultipartFieldName(string disposition) {
            int i = 0;
            while (i < disposition.Length && (disposition[i] == ' ' || disposition[i] == '\t')) i++;
            int kindStart = i;
            while (i < disposition.Length && disposition[i] != ';' && disposition[i] != ' ' && disposition[i] != '\t') i++;
            if (!String.Equals(disposition.Substring(kindStart, i - kindStart), "form-data", StringComparison.OrdinalIgnoreCase)) return null;
            int names = 0; string field = null;
            while (i < disposition.Length) {
                while (i < disposition.Length && (disposition[i] == ' ' || disposition[i] == '\t')) i++;
                if (i == disposition.Length) break;
                if (disposition[i++] != ';') throw new BrokerError(400, "invalid_multipart", "A multipart content disposition is invalid.");
                while (i < disposition.Length && (disposition[i] == ' ' || disposition[i] == '\t')) i++;
                int keyStart = i;
                while (i < disposition.Length && IsMimeTokenChar(disposition[i])) i++;
                if (i == keyStart) throw new BrokerError(400, "invalid_multipart", "A multipart content disposition is invalid.");
                string key = disposition.Substring(keyStart, i - keyStart);
                while (i < disposition.Length && (disposition[i] == ' ' || disposition[i] == '\t')) i++;
                if (i == disposition.Length || disposition[i++] != '=') throw new BrokerError(400, "invalid_multipart", "A multipart content disposition is invalid.");
                while (i < disposition.Length && (disposition[i] == ' ' || disposition[i] == '\t')) i++;
                StringBuilder value = new StringBuilder();
                if (i < disposition.Length && disposition[i] == '"') {
                    i++;
                    bool closed = false;
                    while (i < disposition.Length) {
                        char c = disposition[i++];
                        if (c == '"') { closed = true; break; }
                        if (c == '\\') {
                            if (i == disposition.Length || disposition[i] == '\r' || disposition[i] == '\n') throw new BrokerError(400, "invalid_multipart", "A multipart content disposition is invalid.");
                            c = disposition[i++];
                        }
                        if (c == '\r' || c == '\n' || c == '\0') throw new BrokerError(400, "invalid_multipart", "A multipart content disposition is invalid.");
                        value.Append(c);
                    }
                    if (!closed) throw new BrokerError(400, "invalid_multipart", "A multipart content disposition is invalid.");
                } else {
                    int valueStart = i;
                    while (i < disposition.Length && disposition[i] != ';' && disposition[i] != ' ' && disposition[i] != '\t') i++;
                    if (i == valueStart) throw new BrokerError(400, "invalid_multipart", "A multipart content disposition is invalid.");
                    value.Append(disposition, valueStart, i - valueStart);
                }
                while (i < disposition.Length && (disposition[i] == ' ' || disposition[i] == '\t')) i++;
                if (i < disposition.Length && disposition[i] != ';') throw new BrokerError(400, "invalid_multipart", "A multipart content disposition is invalid.");
                if (String.Equals(key, "name", StringComparison.OrdinalIgnoreCase)) { names++; field = value.ToString(); }
            }
            if (names > 1) throw new BrokerError(400, "invalid_multipart", "A multipart part has an ambiguous field name.");
            return field;
        }
        static string[] RemoteObjects(Dictionary<string, object> body) {
            List<string> result = new List<string>();
            Action<object, string> scan = null;
            scan = (value, field) => {
                Dictionary<string, object> d = Obj(value);
                if (d != null) { foreach (var kv in d) scan(kv.Value, kv.Key); return; }
                object[] list = value as object[]; if (list != null) { foreach (object child in list) scan(child, field); return; }
                string s = value as string;
                if (s != null && (field == "previous_response_id" || field == "file_id" || field == "file_ids" || (field == "container" && !String.IsNullOrEmpty(s)) || field == "vector_store_id" || field == "vector_store_ids" || field == "container_id" || (field == "id" && (s.StartsWith("resp_") || s.StartsWith("file-") || s.StartsWith("file_"))))) result.Add(s);
            };
            scan(body, null); return result.Distinct().ToArray();
        }
        static string[] OpaqueContext(object value) {
            // These blobs may be encrypted or scoped by the provider account.
            // A successful capacity rejection says nothing about their portability.
            // Hash them separately from remote IDs; never persist conversation data.
            List<string> hashes = new List<string>();
            Action<object> scan = null;
            scan = item => {
                Dictionary<string, object> d = Obj(item);
                if (d != null) {
                    string type = Str(Get(d, "type"));
                    bool providerState = type == "reasoning" || type == "compaction";
                    foreach (var kv in d) {
                        string opaque = providerState && kv.Key == "encrypted_content" ? kv.Value as string : null;
                        if (!String.IsNullOrEmpty(opaque)) hashes.Add("opaque:" + ObjectId(opaque));
                        else if (providerState && kv.Key == "encrypted_content" && kv.Value != null && !(kv.Value is string))
                            throw new BrokerError(400, "invalid_opaque_context", "Encrypted provider context must be a string. It was not omitted or sent to another credential.");
                        scan(kv.Value);
                    }
                } else {
                    object[] list = item as object[];
                    if (list != null) foreach (object child in list) scan(child);
                }
            };
            scan(value); return hashes.Distinct().ToArray();
        }
        static bool OnlyFields(Dictionary<string, object> value, params string[] allowed) { return value != null && value.Keys.All(allowed.Contains); }
        static bool PortableInput(object value) {
            if (value is string) return true;
            object[] items = value as object[];
            if (items == null) return false;
            foreach (object item in items) {
                Dictionary<string, object> d = Obj(item);
                string type = Str(Get(d, "type"));
                if ((type == null || type == "message") && OnlyFields(d, "type", "role", "content")) {
                    if (!new[] { "user", "assistant", "developer", "system" }.Contains(Str(Get(d, "role")))) return false;
                    object content = Get(d, "content");
                    if (content is string) continue;
                    object[] parts = content as object[]; if (parts == null) return false;
                    foreach (object part in parts) {
                        Dictionary<string, object> p = Obj(part); string kind = Str(Get(p, "type"));
                        if ((kind == "input_text" || kind == "output_text") && OnlyFields(p, "type", "text") && Get(p, "text") is string) continue;
                        if (kind == "input_image" && OnlyFields(p, "type", "image_url", "detail") && Get(p, "image_url") is string) continue;
                        return false;
                    }
                } else if ((type == "function_call" || type == "custom_tool_call") && OnlyFields(d, "type", "call_id", "name", "arguments", "input", "status")) {
                    if (!(Get(d, "call_id") is string) || !(Get(d, "name") is string)) return false;
                } else if ((type == "function_call_output" || type == "custom_tool_call_output") && OnlyFields(d, "type", "call_id", "output") && Get(d, "output") is string) {
                    if (!(Get(d, "call_id") is string)) return false;
                } else return false;
            }
            return true;
        }
        static bool PortableGeneration(string method, string suffix, Dictionary<string, object> body) {
            if (method != "POST" || body == null || !Regex.IsMatch(suffix, @"^/responses(?:\?[^\r\n]*)?$")) return false;
            if (!OnlyFields(body, "model", "input", "instructions", "tools", "tool_choice", "parallel_tool_calls", "reasoning", "text", "temperature", "top_p", "max_output_tokens", "max_tool_calls", "stream", "stream_options", "store", "include", "metadata", "truncation", "service_tier")) return false;
            if (!PortableInput(Get(body, "input"))) return false;
            object toolsValue = Get(body, "tools");
            object[] tools = toolsValue as object[];
            if (toolsValue != null && tools == null) return false;
            foreach (object tool in tools ?? new object[0]) {
                Dictionary<string, object> t = Obj(tool); string type = Str(Get(t, "type"));
                if (type == "function" && OnlyFields(t, "type", "name", "description", "parameters", "strict")) continue;
                if (type == "custom" && OnlyFields(t, "type", "name", "description", "format")) continue;
                return false;
            }
            return true;
        }
        static string ContextOwner(string identity) {
            string[] parts = (identity ?? "").Split('@');
            KeyRecord key = parts.Length == 2 ? State.keys.Find(k => k.id == parts[0]) : null;
            if (key == null || key.revision != parts[1])
                throw new BrokerError(409, "context_credential_unavailable", "Required remote or encrypted conversation state belongs to a deleted, replaced, or unverified credential. No context was omitted. Continue using verified portable context or the original credential.");
            return key.id;
        }
        static bool HasEligible(Pending pending) {
            string[] candidates = RequestCandidates(pending), remaining = candidates.Where(id => !pending.rejected.Contains(id)).ToArray();
            foreach (string id in remaining.Length == 0 ? candidates : remaining) {
                if (pending.pinned != null && pending.pinned != id) continue;
                KeyRecord key = State.keys.Find(k => k.id == id);
                if (key != null && (pending.credentialProbe || !key.invalid) && (pending.libraryScope || !key.deniedModels.ContainsKey(pending.model)) && RequestCooling(pending, id) <= DateTime.UtcNow) return true;
            }
            return false;
        }
        static KeyRecord Allocate(Pending r, Request client, string pinned) {
            lock (Gate) {
                if (!Queue.Contains(r)) { Queue.Add(r); Queue.Sort((a, b) => a.sequence.CompareTo(b.sequence)); }
                while (true) {
                    if (r.cancelled || client.Closed) throw new BrokerError(499, "cancelled", "Request cancelled.");
                    if (r.pinnedRevision != null && !State.keys.Any(key => key.id == pinned && key.revision == r.pinnedRevision))
                        throw new BrokerError(409, "context_credential_unavailable", "The credential owning this conversation context was replaced or deleted while the request waited. No context was sent to its replacement.");
                    foreach (var required in r.requiredOwners) {
                        string current;
                        bool known = TryObjectOwner(required.Key, out current);
                        if ((!known && !r.initiallyUnknownOwners.Contains(required.Key)) || (known && current != required.Value))
                            throw new BrokerError(409, "context_credential_unavailable", "Ownership of required conversation context changed while the request waited. No context was sent. Review its original credential in Manage API keys before retrying.");
                    }
                    if (r.deadline.HasValue && DateTime.UtcNow >= r.deadline.Value) {
                        Queue.Remove(r);
                        r.status = "Capacity recovery timed out";
                        Monitor.PulseAll(Gate);
                        while (!r.retryRequested && !r.cancelled && !client.Closed) Monitor.Wait(Gate, 100);
                        if (r.cancelled || client.Closed) throw new BrokerError(499, "cancelled", "Request cancelled.");
                        // A user-initiated Retry starts a new bounded recovery
                        // window for the same preserved request body. Automatic
                        // retries still share the preceding single deadline.
                        r.retryRequested = false; r.deadline = DateTime.UtcNow.AddSeconds(RecoverySeconds); r.rejected.Clear();
                        r.sequence = Interlocked.Increment(ref Sequence);
                        if (!Queue.Contains(r)) { Queue.Add(r); Queue.Sort((a, b) => a.sequence.CompareTo(b.sequence)); }
                        r.status = "Retrying capacity recovery";
                        continue;
                    }
                    Pool p = r.libraryScope ? null : EnsurePool(r.model); string[] candidates = RequestCandidates(r);
                    if (candidates.Length == 0) throw new BrokerError(400, "no_enabled_keys", r.libraryScope ? "Add a saved API key in the model menu to discover provider models." : p.automaticFallback ? "Enable or assign an API key for this model." : "Choose or enable a Primary key.");
                    if (pinned != null) candidates = candidates.Where(id => id == pinned).ToArray();
                    if (candidates.Length == 0) throw new BrokerError(409, "context_credential_required", "Required remote conversation state belongs to a different credential. Enable its assignment or continue with portable context.");
                    KeyRecord chosen = null;
                    // Earlier eligible work goes first. A cooling model cannot block an
                    // unrelated model whose provider capacity is currently available.
                    bool head = !Queue.TakeWhile(q => q != r).Any(HasEligible);
                    string[] remaining = candidates.Where(id => !r.rejected.Contains(id)).ToArray();
                    if (remaining.Length == 0) { r.rejected.Clear(); remaining = candidates; }
                    foreach (string id in remaining) {
                        KeyRecord k = Key(id);
                        // Do not silently bypass an invalid Primary as if it were capacity-limited.
                        if (k.invalid && !r.credentialProbe) throw new BrokerError(401, "credential_needs_attention", "The selected key needs attention. Replace it, choose a Primary, or explicitly disable its assignment.");
                        if (!r.libraryScope && k.deniedModels.ContainsKey(r.model)) throw new BrokerError(403, "model_access_denied", "The selected credential is unavailable for this model. Change its assignment or permissions.");
                        if (RequestCooling(r, id) <= DateTime.UtcNow) { chosen = k; break; }
                    }
                    // Parallel scheduling is an explicit per-model choice. Only portable
                    // generation requests may use another enabled credential. Preserve the
                    // ordered attention checks above, including an invalid Primary, and
                    // never change a remote object's owning credential or probe allocation.
                    if (chosen != null && p != null && p.parallelKeys && p.automaticFallback &&
                        r.independentGeneration && pinned == null) {
                        string parallelEndpoint = chosen.endpoint;
                        int least; Inflight.TryGetValue(chosen.id, out least);
                        foreach (string id in remaining) {
                            KeyRecord candidate = Key(id); int count;
                            if (candidate.endpoint != parallelEndpoint || candidate.invalid || candidate.deniedModels.ContainsKey(r.model) || RequestCooling(r, id) > DateTime.UtcNow) continue;
                            Inflight.TryGetValue(id, out count);
                            if (count < least) { chosen = candidate; least = count; }
                        }
                    }
                    if (head && chosen != null) {
                        Queue.Remove(r); int count; Inflight.TryGetValue(chosen.id, out count); Inflight[chosen.id] = count + 1;
                        r.keyId = chosen.id; r.status = r.libraryScope ? "Using saved credential" : p.primaryId == chosen.id ? "Using Primary" : p.parallelKeys && r.independentGeneration && pinned == null ? "Parallel request using Fallback " + (p.fallbackIds.IndexOf(chosen.id) + 1).ToString(CultureInfo.InvariantCulture) + "." : "Primary is busy or unavailable. Using Fallback " + (p.fallbackIds.IndexOf(chosen.id) + 1).ToString(CultureInfo.InvariantCulture) + ".";
                        if (r.initialEndpoint == null) r.initialEndpoint = chosen.endpoint;
                        if (!r.libraryScope && p.primaryId != chosen.id) Notices[r.model] = Tuple.Create(r.status, DateTime.UtcNow.AddSeconds(7));
                        Monitor.PulseAll(Gate);
                        // Snapshot credentials: replacement/deletion does not modify accepted work.
                        return new KeyRecord { id = chosen.id, name = chosen.name, secret = chosen.secret, endpoint = chosen.endpoint, revision = chosen.revision, catalogModels = chosen.catalogModels };
                    }
                    if (!r.deadline.HasValue) r.deadline = DateTime.UtcNow.AddSeconds(RecoverySeconds);
                    r.status = "All enabled keys are busy. Waiting for capacity…";
                    Monitor.Wait(Gate, 100);
                }
            }
        }
        static void Release(string id) { lock (Gate) { int count; if (Inflight.TryGetValue(id, out count)) { if (count <= 1) Inflight.Remove(id); else Inflight[id] = count - 1; } Monitor.PulseAll(Gate); } }
        static string CapacityScope(HttpWebResponse response, byte[] body, KeyRecord key) {
            if ((int)response.StatusCode != 429) return null;
            try {
                Dictionary<string, object> d = Obj(Json().DeserializeObject(Utf8.GetString(body)));
                Dictionary<string, object> error = Obj(Get(d, "error")) ?? d;
                string code = Str(Get(error, "code")), scope;
                if (code == null) return null;
                if ((key.endpoint == Endpoint || TestHttp) && Capacity.TryGetValue(code, out scope)) return scope;
                string host = new Uri(key.endpoint).Host;
                if (host == "api.openai.com" && (code == "rate_limit_exceeded" || code == "slow_down")) return "endpoint";
                if (host == "api.xingchiapi.com" && (code == "gateway_concurrency_limit" || code == "gateway_queue_full")) return "endpoint";
                return null;
            } catch { return null; }
        }
        static void Cooldown(string scope, string key, string model, string retryAfter, string endpoint) {
            double seconds; DateTime date;
            if (!Double.TryParse(retryAfter, NumberStyles.Float, CultureInfo.InvariantCulture, out seconds)) {
                seconds = DateTime.TryParse(retryAfter, CultureInfo.InvariantCulture, DateTimeStyles.AdjustToUniversal, out date) ? Math.Max(1, (date.ToUniversalTime() - DateTime.UtcNow).TotalSeconds) : 1;
            }
            if (Double.IsNaN(seconds) || Double.IsInfinity(seconds)) seconds = 60;
            seconds = Math.Max(1, seconds);
            string name = scope == "credential" ? "key:" + key : scope == "model" ? "model:" + endpoint + ":" + model : scope == "credential-model" ? "key-model:" + key + ":" + model : "endpoint:" + endpoint;
            DateTime until, old;
            try { until = DateTime.UtcNow.AddSeconds(seconds); } catch (ArgumentOutOfRangeException) { until = DateTime.MaxValue; }
            lock (Gate) { if (!Cooldowns.TryGetValue(name, out old) || old < until) Cooldowns[name] = until; Monitor.PulseAll(Gate); }
        }
        static void ObserveObjects(byte[] bytes, KeyRecord key) {
            try {
                Dictionary<string, object> obj = Obj(Json().DeserializeObject(Utf8.GetString(bytes)));
                Dictionary<string, object> response = Obj(Get(obj, "response")) ?? obj;
                string id = Str(Get(response, "id"));
                List<string> indices = OpaqueContext(obj).ToList();
                if (id != null && (id.StartsWith("resp_") || id.StartsWith("file-") || id.StartsWith("file_"))) indices.Add(ObjectId(id));
                // Only provider output items establish container ownership, not arbitrary metadata.
                Action<object> observeContainers = null;
                observeContainers = item => {
                    object[] list = item as object[];
                    if (list != null) { foreach (object child in list) observeContainers(child); return; }
                    Dictionary<string, object> value = Obj(item);
                    if (value == null) return;
                    string container = Str(Get(value, "container_id"));
                    if (Str(Get(value, "type")) == "code_interpreter_call" && !String.IsNullOrEmpty(container)) indices.Add(ObjectId(container));
                    observeContainers(Get(value, "output")); observeContainers(Get(value, "item"));
                };
                observeContainers(response);
                if (indices.Count == 0) return;
                lock (Gate) {
                    string identity = key.id + "@" + key.revision;
                    // Each hashed identifier has its own protected durable record.
                    // A fixed lifetime quota must not reject new accepted responses.
                    foreach (string index in indices) {
                        string existing, owner = identity;
                        bool known = TryObjectOwner(index, out existing);
                        // Repeated IDs or opaque bytes under two credentials do
                        // not prove cross-account portability; leave them ambiguous.
                        if (known && existing != identity) owner = "unverified";
                        if (!known || existing != owner || State.manualOpaqueBindings.ContainsKey(index)) {
                            SaveObjectOwner(index, owner);
                            if (State.manualOpaqueBindings.Remove(index)) Save();
                        }
                    }
                }
            } catch (BrokerError) { throw; } catch { }
        }
        sealed class SseOwnershipObserver : IDisposable {
            const int Maximum = 67108864;
            readonly MemoryStream line = new MemoryStream(), data = new MemoryStream();
            readonly KeyRecord key;
            bool afterCr, firstLine = true, hasData;
            public SseOwnershipObserver(KeyRecord credential) { key = credential; }
            static BrokerError TooLarge() { return new BrokerError(502, "provider_event_too_large", "A provider stream event exceeds the local manager's 64 MiB safety limit. The accepted request was not replayed."); }
            void Dispatch() {
                if (hasData) ObserveObjects(data.ToArray(), key);
                data.SetLength(0); hasData = false;
            }
            void CompleteLine() {
                byte[] bytes = line.ToArray(); line.SetLength(0);
                int offset = firstLine && bytes.Length >= 3 && bytes[0] == 239 && bytes[1] == 187 && bytes[2] == 191 ? 3 : 0;
                firstLine = false;
                int length = bytes.Length - offset;
                if (length == 0) { Dispatch(); return; }
                // SSE field names are case-sensitive. A colon may be followed by
                // one optional space; multiple data fields join with a newline.
                if (length < 4 || bytes[offset] != 'd' || bytes[offset + 1] != 'a' || bytes[offset + 2] != 't' || bytes[offset + 3] != 'a') return;
                int start = offset + 4;
                if (length > 4) {
                    if (bytes[start++] != ':') return;
                    if (start < bytes.Length && bytes[start] == ' ') start++;
                }
                int count = bytes.Length - start;
                if (data.Length + count + (hasData ? 1 : 0) > Maximum) throw TooLarge();
                if (hasData) data.WriteByte(10);
                data.Write(bytes, start, count); hasData = true;
            }
            public void Observe(byte[] bytes, int count) {
                for (int i = 0; i < count; i++) {
                    byte value = bytes[i];
                    if (value == 10 && afterCr) { afterCr = false; continue; }
                    afterCr = value == 13;
                    if (value == 10 || value == 13) CompleteLine();
                    else {
                        if (line.Length >= Maximum) throw TooLarge();
                        line.WriteByte(value);
                    }
                }
            }
            public void Complete() {
                // Some runtimes accept a final event at EOF. Record its ownership
                // before completing the downstream stream as well.
                if (line.Length > 0) CompleteLine();
                Dispatch();
            }
            public void Dispose() { line.Dispose(); data.Dispose(); }
        }
        static void Proxy(Request client) {
            if (client.method != "GET" && client.method != "POST" && client.method != "DELETE") throw new BrokerError(405, "method_not_allowed", "Unsupported provider method.");
            string suffix = client.path.Substring(3);
            if (!Regex.IsMatch(suffix, @"^/(responses(?:/compact)?|model-catalog|models(?:/[^/?]+)?|images/(?:generations|edits)|files(?:/[^/?]+(?:/content)?)?)(?:\?[^\r\n]*)?$")) throw new BrokerError(404, "unsupported_provider_path", "This provider operation is not supported by the local manager.");
            bool nativeCatalog = Regex.IsMatch(suffix, "^/model-catalog(?:\\?[^\\r\\n]*)?$");
            if (nativeCatalog && (client.method != "GET" || client.body.Length != 0)) throw new BrokerError(405, "method_not_allowed", "Catalog discovery requires GET without a body.");
            if (DetectProviders && client.method == "GET" && client.body.Length == 0 && (nativeCatalog || suffix == "/models")) { Reply(client, 200, ProviderPicker(nativeCatalog)); return; }
            if (nativeCatalog && CompanyCatalog()) {
                bool empty;
                lock (Gate) empty = State.keys.Count == 0;
                if (empty) { Reply(client, 200, CompanyPicker()); return; }
            }
            Dictionary<string, object> body = null;
            string contentEncoding = GetHeader(client, "Content-Encoding");
            if (contentEncoding.Length > 0 && !contentEncoding.Equals("identity", StringComparison.OrdinalIgnoreCase))
                throw new BrokerError(415, "unsupported_content_encoding", "Configure the runtime to send uncompressed provider JSON so model selection and credential-bound state can be checked.");
            if (client.body.Length > 0 && GetHeader(client, "Content-Type").StartsWith("application/json", StringComparison.OrdinalIgnoreCase)) {
                body = ParseJson(client.body);
            }
            bool discovery = client.method == "GET" && (nativeCatalog || Regex.IsMatch(suffix, "^/models(?:/[^/?]+)?(?:\\?[^\\r\\n]*)?$"));
            bool neutralFile = String.IsNullOrEmpty(DefaultModel) && Regex.IsMatch(suffix, "^/files(?:/[^/?]+(?:/content)?)?(?:\\?[^\\r\\n]*)?$");
            string model = discovery || neutralFile ? "" : body == null ? DefaultModel : Model(body), pinned = null, pinnedRevision = null;
            if (body == null && GetHeader(client, "Content-Type").StartsWith("multipart/form-data", StringComparison.OrdinalIgnoreCase)) {
                string multipartModel = MultipartModel(client);
                if (multipartModel != null) model = Model(new Dictionary<string, object> { { "model", multipartModel } });
                else if (Regex.IsMatch(suffix, @"^/images/edits(?:\?[^\r\n]*)?$"))
                    throw new BrokerError(400, "invalid_model", "Image edits must contain one model form field.");
            }
            if (!discovery && !neutralFile && String.IsNullOrWhiteSpace(model)) throw new BrokerError(400, "invalid_model", "Select a model before sending this provider request.");
            List<string> objects = RemoteObjects(body).ToList();
            string[] opaqueContext = OpaqueContext(body);
            Dictionary<string, string> requiredOwners = new Dictionary<string, string>();
            HashSet<string> initiallyUnknownOwners = new HashSet<string>();
            Match remotePath = Regex.Match(suffix, "^/files/([^/?]+)"); if (remotePath.Success) objects.Add(remotePath.Groups[1].Value);
            lock (Gate) {
                string[] unknownOpaque = opaqueContext.Where(hash => { string identity; return !TryObjectOwner(hash, out identity); }).ToArray();
                if (unknownOpaque.Length > 0) {
                    string reviewCode = RegisterPendingOpaque(unknownOpaque, model);
                    throw new BrokerError(409, "opaque_context_credential_unknown", "This conversation contains encrypted provider context that has not been verified. No context was omitted or sent. Open the model menu, choose Manage API keys, and review context " + reviewCode + ". Bind it only to the key used in the original conversation, then retry. If you cannot verify the original key, start a new chat with readable context.");
                }
                foreach (string hash in opaqueContext) {
                    string identity;
                    if (!TryObjectOwner(hash, out identity)) throw new BrokerError(409, "opaque_context_credential_unknown", "Review the pending context in Manage API keys before retrying.");
                    requiredOwners[hash] = identity;
                    string owner = ContextOwner(identity);
                    if (pinned != null && pinned != owner) throw new BrokerError(409, "incompatible_remote_objects", "Required encrypted conversation state belongs to different credentials. No context was omitted. Use portable conversation context.");
                    pinned = owner;
                }
                foreach (string obj in objects) {
                    string owner;
                    if (TryObjectOwner(ObjectId(obj), out owner)) {
                        requiredOwners[ObjectId(obj)] = owner;
                        owner = ContextOwner(owner);
                        if (pinned != null && pinned != owner) throw new BrokerError(409, "incompatible_remote_objects", "Required remote objects belong to different credentials. Use portable conversation context.");
                        pinned = owner;
                    } else {
                        // Unknown legacy object scope: pin this request to its original eligible credential;
                        // never guess that a rejected request can move to another account.
                        string[] c = RequestCandidates(new Pending { model = model, libraryScope = discovery || neutralFile });
                        if (c.Length > 0) {
                            if (pinned != null && pinned != c[0]) throw new BrokerError(409, "incompatible_remote_objects", "This request mixes known and unknown credential-bound state. Use portable context.");
                            pinned = c[0];
                            string index = ObjectId(obj);
                            initiallyUnknownOwners.Add(index);
                            requiredOwners[index] = pinned + "@" + Key(pinned).revision;
                        }
                    }
                }
                if (pinned != null) pinnedRevision = Key(pinned).revision;
            }
            Pending r = new Pending { id = Id(), model = model, pinned = pinned, pinnedRevision = pinnedRevision, requiredOwners = requiredOwners, initiallyUnknownOwners = initiallyUnknownOwners, libraryScope = discovery || neutralFile, independentGeneration = client.method == "POST" && Regex.IsMatch(suffix, @"^/(responses|images/(?:generations|edits))(?:\?[^\r\n]*)?$"), sequence = Interlocked.Increment(ref Sequence) };
            r.portableGeneration = PortableGeneration(client.method, suffix, body);
            lock (Gate) Requests.Add(r.id, r);
            try {
                while (true) {
                    KeyRecord key = Allocate(r, client, pinned);
                    HttpWebRequest h = Upstream(suffix, client.method, key, nativeCatalog);
                    bool finished = false;
                    Thread cancel = new Thread(() => {
                        while (!Volatile.Read(ref finished)) {
                            bool abort;
                            lock (Gate) abort = r.cancelled || (r.deadline.HasValue && DateTime.UtcNow >= r.deadline.Value);
                            if (abort || client.Closed) { h.Abort(); return; }
                            Thread.Sleep(50);
                        }
                    }); cancel.IsBackground = true; cancel.Start();
                    try {
                        foreach (string name in new[] { "OpenAI-Beta", "OpenAI-Organization", "OpenAI-Project", "x-openai-actor-authorization" }) {
                            // Organization/project/actor headers originate in the
                            // configured profile and belong only to its endpoint.
                            // A second provider gets its own allowlisted headers.
                            if (name != "OpenAI-Beta" && key.endpoint != Endpoint) continue;
                            if (name == "x-openai-actor-authorization" && Provider(key.endpoint) != null && !String.IsNullOrEmpty(Provider(key.endpoint).actorHeader)) continue;
                            string value; if (client.headers.TryGetValue(name, out value)) h.Headers[name] = value;
                        }
                        string userAgent = GetHeader(client, "User-Agent");
                        if (userAgent.Length > 0 && userAgent.Length <= 4096) h.UserAgent = userAgent;
                        string language = GetHeader(client, "Accept-Language"); if (language.Length > 0 && language.Length <= 1024) h.Headers[HttpRequestHeader.AcceptLanguage] = language;
                        string accept = GetHeader(client, "Accept"); h.Accept = accept.Length == 0 ? "application/json" : accept;
                        if (client.body.Length > 0) {
                            h.ContentType = GetHeader(client, "Content-Type"); h.ContentLength = client.body.Length;
                            using (Stream stream = h.GetRequestStream()) stream.Write(client.body, 0, client.body.Length);
                        }
                        HttpWebResponse response;
                        try { response = (HttpWebResponse)h.GetResponse(); }
                        catch (WebException e) { response = e.Response as HttpWebResponse; if (response == null) throw new BrokerError(r.cancelled || client.Closed ? 499 : 502, "ambiguous_provider_failure", "The provider connection failed and execution may have started. The request was not automatically replayed."); }
                        using (response) {
                            int status = (int)response.StatusCode;
                            if (status >= 300) {
                                byte[] error = ReadLimited(response.GetResponseStream(), 1048576);
                                // A configured metadata service cannot establish
                                // generation-provider capacity or credential health.
                                string scope = nativeCatalog ? null : CapacityScope(response, error, key);
                                if (scope != null) {
                                    lock (Gate) { if (!r.deadline.HasValue) r.deadline = DateTime.UtcNow.AddSeconds(RecoverySeconds); r.rejected.Add(key.id); }
                                    string cooldownScope = r.libraryScope ? scope == "credential-model" ? "credential" : scope == "model" ? "endpoint" : scope : scope;
                                    Cooldown(cooldownScope, key.id, model, response.Headers["Retry-After"], key.endpoint);
                                    if (pinned != null) throw new BrokerError(409, "context_credential_required", "This request needs remote state bound to its original credential. Retry when it is available; it was not replayed on another key.");
                                    continue;
                                }
                                lock (Gate) {
                                    KeyRecord saved = State.keys.Find(k => k.id == key.id);
                                    if (saved != null && saved.secret == key.secret) {
                                        if (status == 401 && !nativeCatalog) saved.invalid = true;
                                        if (!r.libraryScope && (status == 403 || status == 404) && ModelDenied(error)) saved.deniedModels[model] = true;
                                        if ((status == 401 && !nativeCatalog) || (!r.libraryScope && (status == 403 || status == 404) && ModelDenied(error))) Save();
                                    }
                                }
                                // Never expose upstream redirects or raw error bodies that may echo secrets.
                                if (nativeCatalog) throw new BrokerError(status >= 300 && status < 400 ? 502 : status, "catalog_unavailable", "The configured model catalog could not be read. Check its availability and configuration. Provider credential health and model execution permission were not changed; no redirect or automatic credential switch was followed.");
                                if (discovery && status == 403) throw new BrokerError(403, "model_listing_denied", "This credential cannot list provider models. Permission to execute a selected model or tool has not been determined. Use Check models for a different saved credential.");
                                throw ProviderError(status, error, key.secret);
                            }
                            lock (Gate) { r.status = "Response accepted"; r.deadline = null; }
                            bool sse = (response.ContentType ?? "").StartsWith("text/event-stream", StringComparison.OrdinalIgnoreCase);
                            bool jsonResponse = (response.ContentType ?? "").StartsWith("application/json", StringComparison.OrdinalIgnoreCase);
                            if (jsonResponse && !sse) {
                                // Persist object ownership before returning remote IDs to a caller.
                                byte[] content = ReadLimited(response.GetResponseStream(), 67108864);
                                if (nativeCatalog) content = NativeModelCatalog(content);
                                else ObserveObjects(content, key);
                                WriteHead(client, status, response.ContentType, true, r.id);
                                WriteChunk(client.stream, content, content.Length);
                                client.stream.Write(Utf8.GetBytes("0\r\n\r\n"), 0, 5); client.stream.Flush();
                                return;
                            }
                            WriteHead(client, status, response.ContentType ?? "application/octet-stream", true, r.id);
                            using (Stream input = response.GetResponseStream())
                            using (SseOwnershipObserver observer = sse && !nativeCatalog ? new SseOwnershipObserver(key) : null) {
                                byte[] chunk = new byte[16384]; int n;
                                while ((n = input.Read(chunk, 0, chunk.Length)) != 0) {
                                    if (r.cancelled || client.Closed) throw new IOException("Client disconnected.");
                                    // Observe before forwarding the chunk that completes
                                    // an event; never expose completed unrecorded context.
                                    if (observer != null) observer.Observe(chunk, n);
                                    WriteChunk(client.stream, chunk, n);
                                }
                                if (observer != null) observer.Complete();
                                client.stream.Write(Utf8.GetBytes("0\r\n\r\n"), 0, 5); client.stream.Flush();
                            }
                            return;
                        }
                    } catch (Exception) {
                        // Cancel can abort while opening/writing the upstream
                        // request, before GetResponse's WebException handler.
                        // Preserve the cancellation outcome at every phase.
                        if (r.cancelled || client.Closed) throw new BrokerError(499, "cancelled", "Request cancelled.");
                        throw;
                    } finally { Volatile.Write(ref finished, true); Release(key.id); }
                }
            } finally { lock (Gate) { Queue.Remove(r); Requests.Remove(r.id); Monitor.PulseAll(Gate); } }
        }
        static BrokerError ProviderError(int status, byte[] bytes, string secret) {
            string code = null;
            try { Dictionary<string, object> d = Obj(Json().DeserializeObject(Utf8.GetString(bytes))); code = Str(Get(Obj(Get(d, "error")) ?? d, "code")); } catch { }
            string[] known = { "insufficient_quota", "credit_balance_exhausted", "organization_spend_limit_exceeded", "project_spend_limit_exceeded", "invalid_api_key", "model_not_found", "rate_limit_exceeded", "slow_down", "model_access_denied", "model_not_allowed", "permission_denied", "content_policy_violation", "billing_hard_limit_reached", "context_length_exceeded", "session_turn_limit_exceeded" };
            string safe = code != null && code != secret && known.Contains(code) ? code : "provider_rejected";
            // A gateway/server response does not establish whether work started.
            // Keep actionable allowlisted errors (notably turn-limit repair), but
            // classify opaque 5xx failures without echoing provider prose.
            if (status >= 500 && status <= 599 && safe == "provider_rejected") {
                string category = status == 502 ? "provider_gateway_error" : status == 503 ? "provider_unavailable" : status == 504 ? "provider_timeout" : "provider_server_error";
                string explanation = status == 502 ? "The provider gateway failed (502)." : status == 503 ? "The provider is temporarily unavailable (503)." : status == 504 ? "The provider gateway timed out (504)." : "The provider returned a server error.";
                return new BrokerError(status, category, explanation + " Execution status is unknown. Check any completed tool actions before retrying the failed message. Cube-GPT did not replay this request or switch API keys automatically. If it keeps happening, check the provider's service status.");
            }
            string message = status == 401 ? "The provider rejected this credential. Replace it or change its assignment." : status == 403 ? "The provider denied this request. Check model and tool permissions." : status == 429 ? "The provider rejected this request for " + safe + ". It was not classified as a supported temporary capacity rejection." : status >= 300 && status < 400 ? "The provider redirected the request. Credentials were not forwarded." : "The provider rejected the request (" + safe + "). It was not automatically replayed.";
            return new BrokerError(status >= 300 && status < 400 ? 502 : status, safe, message);
        }
        static bool ModelDenied(byte[] bytes) {
            try {
                Dictionary<string, object> d = Obj(Json().DeserializeObject(Utf8.GetString(bytes)));
                string code = Str(Get(Obj(Get(d, "error")) ?? d, "code"));
                return code == "model_not_found" || code == "model_access_denied" || code == "model_not_allowed";
            } catch { return false; }
        }
        static string GetHeader(Request r, string name) { string s; return r.headers.TryGetValue(name, out s) ? s : ""; }
        static byte[] ReadLimited(Stream stream, int maximum) {
            using (MemoryStream output = new MemoryStream()) { byte[] b = new byte[8192]; int n; while ((n = stream.Read(b, 0, b.Length)) > 0) { if (output.Length + n > maximum) throw new BrokerError(413, "body_too_large", "The provider response is too large."); output.Write(b, 0, n); } return output.ToArray(); }
        }
        static string Line(Stream s, int limit) {
            using (MemoryStream b = new MemoryStream()) {
                while (true) {
                    int c = s.ReadByte(); if (c < 0) throw new IOException("Disconnected.");
                    if (c == 13) { if (s.ReadByte() != 10) throw new BrokerError(400, "invalid_http", "HTTP lines must end with CRLF."); return Encoding.ASCII.GetString(b.ToArray()); }
                    if (c < 32 && c != 9 || c > 126) throw new BrokerError(400, "invalid_http", "Invalid HTTP line character.");
                    b.WriteByte((byte)c); if (b.Length > limit) throw new BrokerError(431, "header_too_large", "HTTP header is too large.");
                }
            }
        }
        static byte[] Exact(Stream s, int size) { byte[] b = new byte[size]; int offset = 0, n; while (offset < size) { n = s.Read(b, offset, size - offset); if (n == 0) throw new IOException("Disconnected."); offset += n; } return b; }
        static Request Read(TcpClient client) {
            client.ReceiveTimeout = 30000; client.SendTimeout = 30000;
            Request r = new Request { client = client, stream = client.GetStream() };
            string[] first = Line(r.stream, 8192).Split(' ');
            if (first.Length != 3 || (first[2] != "HTTP/1.1" && first[2] != "HTTP/1.0") || !Regex.IsMatch(first[0], "^[A-Z]+$")) throw new BrokerError(400, "invalid_http", "Invalid local request.");
            r.method = first[0]; r.path = first[1];
            if (!r.path.StartsWith("/") || r.path.Contains("..") || r.path.Contains("\\") || r.path.Contains("%")) throw new BrokerError(400, "invalid_path", "Invalid local request path.");
            int total = 0;
            while (true) { string line = Line(r.stream, 8192); if (line.Length == 0) break; total += line.Length; if (total > 32768) throw new BrokerError(431, "header_too_large", "HTTP headers are too large."); int colon = line.IndexOf(':'); if (colon <= 0) throw new BrokerError(400, "invalid_http", "Invalid header."); string name = line.Substring(0, colon), value = line.Substring(colon + 1).Trim(); if (!Regex.IsMatch(name, "^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")) throw new BrokerError(400, "invalid_http", "Invalid HTTP header name."); if (r.headers.ContainsKey(name)) throw new BrokerError(400, "duplicate_header", "Duplicate local HTTP header."); r.headers.Add(name, value); }
            string expectedHost = "127.0.0.1:" + ((IPEndPoint)Listener.LocalEndpoint).Port;
            if (GetHeader(r, "Host") != expectedHost || GetHeader(r, "Origin").Length > 0) throw new BrokerError(403, "local_origin_required", "Only authenticated native local requests are accepted.");
            string auth = GetHeader(r, "Authorization");
            if (!ConstantEquals(auth, "Bearer " + Token)) throw new BrokerError(401, "local_auth_required", "Local session authentication required.");
            string transfer = GetHeader(r, "Transfer-Encoding"), length = GetHeader(r, "Content-Length");
            if (transfer.Length > 0 && length.Length > 0) throw new BrokerError(400, "invalid_framing", "Ambiguous HTTP framing.");
            if (length.Length > 0 && !Regex.IsMatch(length, "^[0-9]+$")) throw new BrokerError(400, "invalid_framing", "Content-Length must be an unsigned decimal integer.");
            int maximumBody = r.path == "/admin" ? 131072 : 67108864;
            if (GetHeader(r, "Expect").Equals("100-continue", StringComparison.OrdinalIgnoreCase)) { byte[] interim = Utf8.GetBytes("HTTP/1.1 100 Continue\r\n\r\n"); r.stream.Write(interim, 0, interim.Length); }
            if (transfer.Length > 0) {
                if (!transfer.Equals("chunked", StringComparison.OrdinalIgnoreCase)) throw new BrokerError(400, "invalid_framing", "Unsupported transfer encoding.");
                using (MemoryStream body = new MemoryStream()) {
                    while (true) {
                        string count = Line(r.stream, 100).Split(';')[0]; int n;
                        if (!Regex.IsMatch(count, "^[0-9A-Fa-f]+$") || !Int32.TryParse(count, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out n) || n < 0 || body.Length + n > maximumBody) throw new BrokerError(413, "body_too_large", "Request body is too large.");
                        if (n == 0) { if (Line(r.stream, 8192) != "") throw new BrokerError(400, "unsupported_trailer", "HTTP trailers are unsupported."); break; }
                        byte[] block = Exact(r.stream, n); body.Write(block, 0, n); if (Line(r.stream, 2) != "") throw new BrokerError(400, "invalid_framing", "Invalid chunk framing.");
                    } r.body = body.ToArray();
                }
            } else { int n = 0; if (length.Length > 0 && (!Int32.TryParse(length, out n) || n < 0 || n > maximumBody)) throw new BrokerError(413, "body_too_large", "Request body is too large."); r.body = Exact(r.stream, n); }
            return r;
        }
        static bool ConstantEquals(string a, string b) { int diff = a.Length ^ b.Length; int n = Math.Min(a.Length, b.Length); for (int i = 0; i < n; i++) diff |= a[i] ^ b[i]; return diff == 0; }
        static void SetOwner(int pid) {
            Process process = Process.GetProcessById(pid);
            if (process.HasExited || pid == Process.GetCurrentProcess().Id) throw new BrokerError(400, "invalid_owner", "The application process is not running.");
            lock (OwnerGate) { if (Owner != null) Owner.Dispose(); Owner = process; }
        }
        static void WatchOwner() {
            while (true) {
                Thread.Sleep(500);
                lock (OwnerGate) { if (Owner != null && Owner.HasExited) Environment.Exit(0); }
            }
        }
        static void WriteHead(Request r, int status, string type, bool chunked, string requestId) {
            string safeType = type.Replace("\r", "").Replace("\n", "");
            string head = "HTTP/1.1 " + status + " " + (status < 300 ? "OK" : "Error") + "\r\nContent-Type: " + safeType + "\r\nConnection: close\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n" + (chunked ? "Transfer-Encoding: chunked\r\n" : "") + (requestId == null ? "" : "X-Cube-Request-Id: " + requestId + "\r\n") + "\r\n";
            byte[] b = Utf8.GetBytes(head); r.headersSent = true; r.stream.Write(b, 0, b.Length); r.stream.Flush();
        }
        static void WriteChunk(Stream stream, byte[] bytes, int n) { if (n <= 0) return; byte[] prefix = Utf8.GetBytes(n.ToString("x", CultureInfo.InvariantCulture) + "\r\n"); stream.Write(prefix, 0, prefix.Length); stream.Write(bytes, 0, n); stream.WriteByte(13); stream.WriteByte(10); stream.Flush(); }
        static void Reply(Request r, int status, object body) { byte[] b = Utf8.GetBytes(Json().Serialize(body)); WriteHead(r, status, "application/json; charset=utf-8", true, null); WriteChunk(r.stream, b, b.Length); byte[] end = Utf8.GetBytes("0\r\n\r\n"); r.stream.Write(end, 0, end.Length); r.stream.Flush(); }
        static void Serve(object value) {
            TcpClient client = (TcpClient)value; Request r = null;
            try {
                r = Read(client);
                if (r.path == "/admin" && r.method == "POST") {
                    if (r.body.Length > 131072) throw new BrokerError(413, "body_too_large", "Management request is too large.");
                    Dictionary<string, object> d;
                    d = ParseJson(r.body);
                    if (d == null) throw new BrokerError(400, "invalid_json", "Management JSON must be an object.");
                    Reply(r, 200, Admin(d, r));
                } else if (r.path.StartsWith("/v1/", StringComparison.Ordinal)) Proxy(r);
                else throw new BrokerError(404, "not_found", "Local operation not found.");
            } catch (BrokerError e) { try { if (r == null) r = new Request { stream = client.GetStream() }; if (!r.headersSent) Reply(r, e.status, new { error = new { code = e.code, message = e.Message } }); } catch { } }
            catch (Exception e) { if (TestHttp) Console.Error.WriteLine(e.GetType().Name + ": " + e.StackTrace); try { if (r != null && !r.headersSent) Reply(r, 502, new { error = new { code = "local_request_failed", message = "The request stopped. It was not automatically replayed." } }); } catch { } }
            finally {
                // Early authentication/header rejection can leave an already-sent body unread.
                // Drain only bytes already available after shutting down the response direction,
                // so Windows does not reset and discard the completed error response.
                try {
                    client.Client.Shutdown(SocketShutdown.Send);
                    byte[] discard = new byte[4096]; int drained = 0;
                    while (client.Available > 0 && drained < 1048576) { int n = client.GetStream().Read(discard, 0, Math.Min(discard.Length, client.Available)); if (n <= 0) break; drained += n; }
                } catch { }
                client.Close();
            }
        }
        public static int Main(string[] args) {
            AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling", false);
            AppContext.SetSwitch("Switch.System.IO.BlockLongPaths", false);
            Mutex mutex = null;
            try {
                Dictionary<string, string> options = new Dictionary<string, string>();
                bool importLegacy = false, settingsInput = false;
                for (int i = 0; i < args.Length; i++) { if (args[i] == "--test-upstream-http") { TestHttp = true; continue; } if (args[i] == "--import-legacy") { importLegacy = true; continue; } if (args[i] == "--provider-settings-stdin") { settingsInput = true; continue; } if (i + 1 >= args.Length || !args[i].StartsWith("--")) throw new ArgumentException("Invalid manager arguments."); options.Add(args[i], args[++i]); }
                Profile = Path.GetFullPath(options["--profile"]); Store = Path.Combine(Profile, "api-keys.dpapi"); Session = Path.GetFullPath(options["--session"]); options.TryGetValue("--model", out DefaultModel);
                Uri provider;
                if (!Uri.TryCreate(options["--provider"].TrimEnd('/'), UriKind.Absolute, out provider) || provider.UserInfo.Length > 0 || provider.Query.Length > 0 || provider.Fragment.Length > 0 || (provider.Scheme != "https" && !(TestHttp && provider.Scheme == "http" && provider.IsLoopback))) throw new ArgumentException("The provider must be an HTTPS endpoint.");
                Endpoint = provider.AbsoluteUri.TrimEnd('/');
                Providers = new[] {
                    new ProviderDefinition { id = "xingchi", name = "Xingchi", endpoint = "https://api.xingchiapi.com/v1" },
                    new ProviderDefinition { id = "jarvisai", name = "JarvisAI", endpoint = "https://jarvisai.to/v1", actorHeader = "local-image-extension" },
                    new ProviderDefinition { id = "omniai", name = "OmniAI", endpoint = "https://sub.omniai.cc/v1" }
                };
                string testProviders;
                bool fixtureProviders = options.TryGetValue("--test-provider-registry", out testProviders);
                if (fixtureProviders) {
                    if (!TestHttp) throw new ArgumentException("Fixture providers require loopback test mode.");
                    PlainPath(testProviders);
                    ProviderDefinition[] fixtures = Json().Deserialize<ProviderDefinition[]>(File.ReadAllText(testProviders, Utf8));
                    if (fixtures == null || fixtures.Length != Providers.Length) throw new ArgumentException("Invalid fixture providers.");
                    foreach (ProviderDefinition item in Providers) {
                        ProviderDefinition fixture = fixtures.Single(p => p != null && p.id == item.id);
                        Uri uri;
                        if (!Uri.TryCreate(fixture.endpoint, UriKind.Absolute, out uri) || uri.Scheme != "http" || !uri.IsLoopback || uri.UserInfo.Length != 0 || uri.Query.Length != 0 || uri.Fragment.Length != 0) throw new ArgumentException("Invalid fixture endpoint.");
                        item.endpoint = uri.AbsoluteUri.TrimEnd('/');
                    }
                    if (Providers.Select(p => p.endpoint).Distinct().Count() != Providers.Length) throw new ArgumentException("Fixture endpoints must be distinct.");
                    string milliseconds;
                    if (options.TryGetValue("--test-detection-ms", out milliseconds)) DetectionMilliseconds = Math.Max(100, Math.Min(7000, Int32.Parse(milliseconds, CultureInfo.InvariantCulture)));
                }
                DetectProviders = fixtureProviders || Provider(Endpoint) != null;
                ModelCatalog = new Uri(Endpoint + "/models");
                string settingsFile;
                bool settingsFileInput = options.TryGetValue("--provider-settings-file", out settingsFile);
                if (settingsInput && settingsFileInput) throw new ArgumentException("Ambiguous catalog configuration.");
                if (settingsInput || settingsFileInput) {
                    byte[] settingsBytes;
                    if (settingsFileInput) {
                        string settingsPath = Path.GetFullPath(settingsFile);
                        PlainPath(settingsPath);
                        if (Path.GetDirectoryName(settingsPath) != Profile || !Regex.IsMatch(Path.GetFileName(settingsPath), @"^\.provider-start-[a-f0-9]{32}\.dpapi$")) throw new ArgumentException("Invalid catalog configuration.");
                        byte[] encrypted;
                        using (FileStream input = new FileStream(StoragePath(settingsPath), FileMode.Open, FileAccess.Read, FileShare.Read)) encrypted = ReadLimited(input, 131072);
                        try { settingsBytes = ProtectedData.Unprotect(encrypted, null, DataProtectionScope.CurrentUser); }
                        finally { Array.Clear(encrypted, 0, encrypted.Length); }
                    } else settingsBytes = ReadLimited(Console.OpenStandardInput(), 65536);
                    Dictionary<string, object> settings;
                    try { if (settingsBytes.Length > 65536) throw new ArgumentException("Invalid catalog configuration."); settings = ParseJson(settingsBytes); }
                    finally { Array.Clear(settingsBytes, 0, settingsBytes.Length); }
                    if (settings.Keys.Any(k => k != "modelCatalogUrl")) throw new ArgumentException("Invalid catalog configuration.");
                    object value = Get(settings, "modelCatalogUrl");
                    if (value != null && !(value is string)) throw new ArgumentException("Invalid catalog configuration.");
                    string configured = value as string;
                    if (!String.IsNullOrEmpty(configured)) {
                        Uri catalog;
                        if (configured.Length > 16384 || !Uri.TryCreate(configured, UriKind.Absolute, out catalog) || catalog.UserInfo.Length > 0 || catalog.Fragment.Length > 0 ||
                            (catalog.Scheme != "https" && !(TestHttp && catalog.Scheme == "http" && catalog.IsLoopback))) throw new ArgumentException("The model catalog must be an HTTPS endpoint.");
                        ModelCatalog = catalog;
                    }
                }
                bool owns; mutex = new Mutex(true, "Local\\CubeGptBroker-" + ObjectId(Profile.ToUpperInvariant()).Replace('/', '_').Replace('+', '-'), out owns);
                if (!owns) throw new IOException("A local key manager already owns this profile.");
                // OpenAI's documented temporary rate errors have conservatively endpoint-wide scope.
                // Additional provider-specific concurrency adapters require an explicit audited policy.
                if (provider.Host == "api.openai.com") { Capacity["rate_limit_exceeded"] = "endpoint"; Capacity["slow_down"] = "endpoint"; }
                if (provider.Host == "api.xingchiapi.com") { Capacity["gateway_concurrency_limit"] = "endpoint"; Capacity["gateway_queue_full"] = "endpoint"; }
                string policy;
                if (options.TryGetValue("--capacity-policy", out policy)) {
                    PlainPath(policy); CapacityRule[] rules = Json().Deserialize<CapacityRule[]>(File.ReadAllText(policy, Utf8));
                    foreach (CapacityRule rule in rules) { if (rule == null || !Regex.IsMatch(rule.code ?? "", "^[a-zA-Z0-9_.-]{1,100}$") || !new[] { "credential", "model", "credential-model", "endpoint" }.Contains(rule.scope)) throw new IOException("Invalid audited capacity policy."); Capacity[rule.code] = rule.scope; }
                }
                string seconds; if (TestHttp && options.TryGetValue("--test-recovery-seconds", out seconds)) RecoverySeconds = Math.Max(1, Math.Min(60, Int32.Parse(seconds, CultureInfo.InvariantCulture)));
                ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12; ServicePointManager.DefaultConnectionLimit = 100;
                ThreadPool.SetMinThreads(32, 32); Load();
                if (importLegacy) CheckLegacyReplacement(true);
                string ownerPid; if (options.TryGetValue("--owner-pid", out ownerPid)) SetOwner(Int32.Parse(ownerPid, CultureInfo.InvariantCulture));
                new Thread(WatchOwner) { IsBackground = true }.Start();
                byte[] token = new byte[32]; using (RandomNumberGenerator random = RandomNumberGenerator.Create()) random.GetBytes(token); Token = Convert.ToBase64String(token); Array.Clear(token, 0, token.Length);
                int port = options.ContainsKey("--port") ? Int32.Parse(options["--port"], CultureInfo.InvariantCulture) : 0;
                Listener = new TcpListener(IPAddress.Loopback, port); Listener.Start(128); port = ((IPEndPoint)Listener.LocalEndpoint).Port;
                AtomicWrite(Session, Utf8.GetBytes(Json().Serialize(new { pid = Process.GetCurrentProcess().Id, baseUrl = "http://127.0.0.1:" + port + "/v1", adminUrl = "http://127.0.0.1:" + port + "/admin", token = Token })), true);
                Console.WriteLine("Cube-GPT local request manager ready.");
                while (true) { TcpClient client = Listener.AcceptTcpClient(); ThreadPool.QueueUserWorkItem(Serve, client); }
            } catch (Exception) { Console.Error.WriteLine("Cube-GPT local request manager could not start. Check the provider configuration, profile storage, or existing manager process."); return 1; }
            finally { if (Listener != null) Listener.Stop(); if (mutex != null) mutex.Dispose(); }
        }
    }
}
