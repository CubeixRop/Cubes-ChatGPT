using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace CubeGpt
{
    // The enclosing EXE supplies BuildInfo as compiled constants. No trust value
    // is read from the writable application store or its JSON manifest.
    public static class BundleStore
    {
        private const string RootFolder = "ChatGPT-Company";
        private const string ManifestName = "PACKAGE-MANIFEST.json";
        private const int ManifestLimit = 16 * 1024 * 1024;
        private const uint InvalidAttributes = 0xffffffff;
        private const uint DirectoryAttribute = 0x10;
        private const uint ReparseAttribute = 0x400;
        private const int MaxFiles = 50000;

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern uint GetFileAttributesW(string path);

        private sealed class UnsafeStoreException : IOException
        {
            public UnsafeStoreException(string message) : base(message) { }
        }

        private sealed class Record
        {
            public string Relative;
            public long Bytes;
            public string Sha256;
        }

        private sealed class Reporter
        {
            private readonly Action<int, string> callback;
            private int last = -1;
            private string message;
            public Reporter(Action<int, string> value) { callback = value; }
            public void Report(int percent, string text)
            {
                percent = Math.Max(0, Math.Min(100, percent));
                if (callback != null && (percent != last || text != message))
                    callback(percent, text);
                last = percent;
                message = text;
            }
        }

        private static string Full(string path)
        {
            if (String.IsNullOrWhiteSpace(path)) throw new ArgumentException("A storage path is required.");
            string value = Path.GetFullPath(path);
            string root = Path.GetPathRoot(value);
            return value.Length > root.Length ? value.TrimEnd('\\', '/') : value;
        }

        private static string Long(string path)
        {
            if (path.StartsWith(@"\\?\", StringComparison.Ordinal)) return path;
            return path.StartsWith(@"\\", StringComparison.Ordinal)
                ? @"\\?\UNC\" + path.Substring(2) : @"\\?\" + path;
        }

        private static string WithoutLongPrefix(string path)
        {
            if (path.StartsWith(@"\\?\UNC\", StringComparison.OrdinalIgnoreCase)) return @"\\" + path.Substring(8);
            return path.StartsWith(@"\\?\", StringComparison.Ordinal) ? path.Substring(4) : path;
        }

        private static uint Attributes(string path)
        {
            uint attributes = GetFileAttributesW(Long(path));
            if (attributes == InvalidAttributes)
            {
                int error = Marshal.GetLastWin32Error();
                if (error != 2 && error != 3) throw new Win32Exception(error, "Cannot inspect the Cube-GPT application store.");
            }
            return attributes;
        }

        private static void AssertPlainAncestors(string path)
        {
            string current = Full(path);
            while (!String.IsNullOrEmpty(current))
            {
                uint attributes = Attributes(current);
                if (attributes != InvalidAttributes && (attributes & ReparseAttribute) != 0)
                    throw new UnsafeStoreException("Cube-GPT cannot use a linked or redirected application store.");
                string parent = Path.GetDirectoryName(current);
                if (String.Equals(parent, current, StringComparison.OrdinalIgnoreCase)) break;
                current = parent;
            }
        }

        private static void MakeDirectory(string path)
        {
            AssertPlainAncestors(path);
            Directory.CreateDirectory(Long(path));
            AssertPlainAncestors(path);
        }

        private static List<string> PlainFiles(string root)
        {
            AssertPlainAncestors(root);
            uint initial = Attributes(root);
            if (initial == InvalidAttributes || (initial & DirectoryAttribute) == 0)
                throw new InvalidDataException("The Cube-GPT application folder is missing.");
            List<string> files = new List<string>();
            Stack<string> pending = new Stack<string>();
            pending.Push(root);
            while (pending.Count > 0)
            {
                string current = pending.Pop();
                uint currentAttributes = Attributes(current);
                if (currentAttributes == InvalidAttributes) throw new InvalidDataException("An application folder is missing.");
                if ((currentAttributes & ReparseAttribute) != 0)
                    throw new UnsafeStoreException("Linked files are not allowed in the Cube-GPT application store.");
                foreach (string entryLong in Directory.GetFileSystemEntries(Long(current)))
                {
                    string entry = WithoutLongPrefix(entryLong);
                    uint attributes = Attributes(entry);
                    if (attributes == InvalidAttributes) throw new InvalidDataException("An application file is missing.");
                    if ((attributes & ReparseAttribute) != 0)
                        throw new UnsafeStoreException("Linked files are not allowed in the Cube-GPT application store.");
                    if ((attributes & DirectoryAttribute) != 0) pending.Push(entry);
                    else
                    {
                        files.Add(entry);
                        if (files.Count > MaxFiles + 1) throw new InvalidDataException("The application store contains unexpected files.");
                    }
                }
            }
            return files;
        }

        private static void ValidateRelative(string relative)
        {
            if (String.IsNullOrEmpty(relative) || relative.Length > 30000 || relative.IndexOf('\\') >= 0 || relative.IndexOf(':') >= 0)
                throw new InvalidDataException("An application path is invalid.");
            string[] segments = relative.Split('/');
            foreach (string segment in segments)
            {
                if (segment.Length == 0 || segment == "." || segment == ".." || segment.EndsWith(".", StringComparison.Ordinal) || segment.EndsWith(" ", StringComparison.Ordinal))
                    throw new InvalidDataException("An application path is invalid.");
                foreach (char character in segment)
                    if (character < 32 || "<>\"|?*".IndexOf(character) >= 0)
                        throw new InvalidDataException("An application path is invalid.");
                string stem = segment.Split('.')[0];
                if (Regex.IsMatch(stem, @"^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9]|LPT[1-9])$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
                    throw new InvalidDataException("A reserved application path is not allowed.");
            }
        }

        private static string Join(string root, string relative)
        {
            ValidateRelative(relative);
            string value = Full(Path.Combine(root, relative.Replace('/', '\\')));
            if (!value.StartsWith(root.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("An application path escapes its folder.");
            return value;
        }

        private static bool IsHash(string value)
        {
            return value != null && Regex.IsMatch(value, "^[0-9a-fA-F]{64}$", RegexOptions.CultureInvariant);
        }

        private static string Hash(Stream stream)
        {
            using (SHA256 hash = SHA256.Create())
                return BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
        }

        private static string HashFile(string file)
        {
            using (FileStream stream = new FileStream(Long(file), FileMode.Open, FileAccess.Read, FileShare.Read)) return Hash(stream);
        }

        private static byte[] ReadManifest(string root)
        {
            string path = Join(root, ManifestName);
            AssertPlainAncestors(path);
            uint attributes = Attributes(path);
            if (attributes == InvalidAttributes || (attributes & DirectoryAttribute) != 0)
                throw new InvalidDataException("The Cube-GPT application manifest is missing.");
            using (FileStream file = new FileStream(Long(path), FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                if (file.Length < 2 || file.Length > ManifestLimit) throw new InvalidDataException("The application manifest is invalid.");
                if (!String.Equals(Hash(file), BuildInfo.ManifestSha256, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("The Cube-GPT application manifest was changed.");
                file.Position = 0;
                byte[] bytes = new byte[(int)file.Length];
                int offset = 0;
                while (offset < bytes.Length)
                {
                    int count = file.Read(bytes, offset, bytes.Length - offset);
                    if (count == 0) throw new EndOfStreamException("The application manifest is incomplete.");
                    offset += count;
                }
                return bytes;
            }
        }

        private static List<Record> Records(byte[] bytes)
        {
            Dictionary<string, object> document;
            try
            {
                JavaScriptSerializer serializer = new JavaScriptSerializer();
                serializer.MaxJsonLength = ManifestLimit;
                serializer.RecursionLimit = 32;
                string text = new UTF8Encoding(false, true).GetString(bytes).TrimStart('\uFEFF');
                document = serializer.DeserializeObject(text) as Dictionary<string, object>;
            }
            catch (Exception error)
            {
                if (!(error is ArgumentException) && !(error is InvalidOperationException)) throw;
                throw new InvalidDataException("The application manifest cannot be read.", error);
            }
            object value;
            if (document == null || !document.TryGetValue("version", out value) || !(value is string) || (string)value != BuildInfo.Version)
                throw new InvalidDataException("The application manifest version is incorrect.");
            if (!document.TryGetValue("package", out value) || !(value is string) || (string)value != RootFolder)
                throw new InvalidDataException("The application manifest package is incorrect.");
            if (!document.TryGetValue("files", out value) || !(value is object[]))
                throw new InvalidDataException("The application manifest has no inventory.");
            object[] entries = (object[])value;
            if (entries.Length == 0 || entries.Length > MaxFiles) throw new InvalidDataException("The application inventory is invalid.");
            List<Record> records = new List<Record>();
            HashSet<string> names = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (object entry in entries)
            {
                Dictionary<string, object> item = entry as Dictionary<string, object>;
                object path, length, digest;
                if (item == null || item.Count != 3 || !item.TryGetValue("path", out path) || !(path is string) ||
                    !item.TryGetValue("bytes", out length) || (!(length is int) && !(length is long)) ||
                    !item.TryGetValue("sha256", out digest) || !(digest is string) || !IsHash((string)digest))
                    throw new InvalidDataException("An application inventory record is invalid.");
                string relative = (string)path;
                ValidateRelative(relative);
                long size = Convert.ToInt64(length);
                if (size < 0 || size > 6L * 1024 * 1024 * 1024 || relative.Equals(ManifestName, StringComparison.OrdinalIgnoreCase) || !names.Add(relative))
                    throw new InvalidDataException("The application inventory contains an invalid or duplicate file.");
                records.Add(new Record { Relative = relative, Bytes = size, Sha256 = (string)digest });
            }
            return records;
        }

        // Read-only integrity verification, also used by the build's actual-payload test.
        public static void Verify(string bundleRoot, Action<int, string> progress)
        {
            ValidateBuildInfo();
            VerifyInternal(Full(bundleRoot), new Reporter(progress), 0, 100);
        }

        private static void VerifyInternal(string root, Reporter reporter, int start, int end)
        {
            reporter.Report(start, "Checking Cube-GPT application files...");
            List<string> actual = PlainFiles(root); // Refuse links before reading anything within the store.
            List<Record> records = Records(ReadManifest(root));
            if (actual.Count != records.Count + 1) throw new InvalidDataException("The Cube-GPT application inventory was changed.");
            HashSet<string> expected = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            expected.Add(ManifestName);
            foreach (Record record in records) expected.Add(record.Relative);
            string prefix = root.TrimEnd('\\') + "\\";
            foreach (string file in actual)
            {
                if (!file.StartsWith(prefix, StringComparison.OrdinalIgnoreCase) || !expected.Contains(file.Substring(prefix.Length).Replace('\\', '/')))
                    throw new InvalidDataException("The application store contains an unexpected file.");
            }
            int index = 0;
            foreach (Record record in records)
            {
                string path = Join(root, record.Relative);
                AssertPlainAncestors(path);
                uint attributes = Attributes(path);
                if (attributes == InvalidAttributes || (attributes & DirectoryAttribute) != 0)
                    throw new InvalidDataException("A Cube-GPT application file is missing.");
                using (FileStream file = new FileStream(Long(path), FileMode.Open, FileAccess.Read, FileShare.Read))
                {
                    if (file.Length != record.Bytes || !String.Equals(Hash(file), record.Sha256, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("A Cube-GPT application file was changed or is incomplete.");
                }
                index++;
                reporter.Report(start + (int)((long)(end - start) * index / records.Count), "Checking Cube-GPT application files...");
            }
        }

        private static void ValidateBuildInfo()
        {
            if (String.IsNullOrEmpty(BuildInfo.Version) || !Regex.IsMatch(BuildInfo.Version, @"\A(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2,3}\z", RegexOptions.CultureInvariant) ||
                BuildInfo.PayloadBytes <= 0 || !IsHash(BuildInfo.PayloadSha256) || !IsHash(BuildInfo.ManifestSha256))
                throw new InvalidDataException("The Cube-GPT executable build information is invalid.");
        }

        private static BoundedStream OpenPayload(FileStream file)
        {
            if (file.Length < 1056) throw new InvalidDataException("The Cube-GPT executable is incomplete.");
            file.Position = file.Length - 32;
            byte[] trailer = new byte[32];
            int read = 0;
            while (read < trailer.Length)
            {
                int count = file.Read(trailer, read, trailer.Length - read);
                if (count == 0) throw new InvalidDataException("The Cube-GPT executable is incomplete.");
                read += count;
            }
            long offset = BitConverter.ToInt64(trailer, 8);
            long length = BitConverter.ToInt64(trailer, 16);
            long reserved = BitConverter.ToInt64(trailer, 24);
            if (Encoding.ASCII.GetString(trailer, 0, 8) != "CUBEGPT1" || reserved != 0 || offset < 1024 || length <= 0 ||
                length != BuildInfo.PayloadBytes || offset > file.Length - 32 || length != file.Length - 32 - offset)
                throw new InvalidDataException("The Cube-GPT executable payload is invalid.");
            return new BoundedStream(file, offset, length);
        }

        private static void VerifyPayload(BoundedStream payload, Reporter reporter)
        {
            payload.Position = 0;
            byte[] buffer = new byte[1024 * 1024];
            long total = 0;
            using (SHA256 hash = SHA256.Create())
            {
                int count;
                while ((count = payload.Read(buffer, 0, buffer.Length)) > 0)
                {
                    hash.TransformBlock(buffer, 0, count, buffer, 0);
                    total += count;
                    reporter.Report((int)(15L * total / payload.Length), "Checking the Cube-GPT executable...");
                }
                hash.TransformFinalBlock(new byte[0], 0, 0);
                string digest = BitConverter.ToString(hash.Hash).Replace("-", "").ToLowerInvariant();
                if (total != BuildInfo.PayloadBytes || !String.Equals(digest, BuildInfo.PayloadSha256, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("The Cube-GPT executable is damaged or was changed. Download a fresh copy.");
            }
            payload.Position = 0;
        }

        private static void Extract(BoundedStream payload, string stage, Reporter reporter)
        {
            string prefix = RootFolder + "/";
            using (ZipArchive archive = new ZipArchive(payload, ZipArchiveMode.Read, true))
            {
                if (archive.Entries.Count == 0 || archive.Entries.Count > MaxFiles + 1024)
                    throw new InvalidDataException("The executable contains an invalid application inventory.");
                HashSet<string> names = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                HashSet<string> fileNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                long bytes = 0;
                foreach (ZipArchiveEntry entry in archive.Entries)
                {
                    string name = entry.FullName;
                    bool directory = name.EndsWith("/", StringComparison.Ordinal);
                    string trimmed = directory ? name.Substring(0, name.Length - 1) : name;
                    ValidateRelative(trimmed);
                    if ((trimmed != RootFolder && !name.StartsWith(prefix, StringComparison.Ordinal)) || !names.Add(trimmed))
                        throw new InvalidDataException("The executable contains an invalid or duplicate application path.");
                    uint mode = ((uint)entry.ExternalAttributes >> 16) & 0xf000;
                    if (((uint)entry.ExternalAttributes & ReparseAttribute) != 0 || (mode != 0 && mode != 0x8000 && mode != 0x4000) || (directory && mode == 0x8000) || (!directory && mode == 0x4000))
                        throw new InvalidDataException("Linked or special archive entries are not allowed.");
                    if (directory)
                    {
                        if (entry.Length != 0) throw new InvalidDataException("An archive directory contains data.");
                    }
                    else
                    {
                        if (!name.StartsWith(prefix, StringComparison.Ordinal) || entry.Length < 0 || entry.Length > 6L * 1024 * 1024 * 1024)
                            throw new InvalidDataException("An archive file is invalid.");
                        fileNames.Add(trimmed);
                        bytes = checked(bytes + entry.Length);
                        if (bytes > 16L * 1024 * 1024 * 1024) throw new InvalidDataException("The application archive is too large.");
                    }
                }
                // Reject file-as-directory collisions before creating any payload file.
                foreach (string name in names)
                {
                    string parent = name;
                    while ((parent = ParentRelative(parent)) != null)
                        if (fileNames.Contains(parent)) throw new InvalidDataException("An archive path collides with a file.");
                }
                long copied = 0;
                byte[] buffer = new byte[1024 * 1024];
                foreach (ZipArchiveEntry entry in archive.Entries)
                {
                    bool directory = entry.FullName.EndsWith("/", StringComparison.Ordinal);
                    string relative = directory ? entry.FullName.Substring(0, entry.FullName.Length - 1) : entry.FullName;
                    string output = Join(stage, relative);
                    if (directory) { MakeDirectory(output); continue; }
                    MakeDirectory(Path.GetDirectoryName(output));
                    AssertPlainAncestors(output);
                    using (Stream input = entry.Open())
                    using (FileStream file = new FileStream(Long(output), FileMode.CreateNew, FileAccess.Write, FileShare.None))
                    {
                        long entryBytes = 0;
                        int count;
                        while ((count = input.Read(buffer, 0, buffer.Length)) > 0)
                        {
                            entryBytes = checked(entryBytes + count);
                            if (entryBytes > entry.Length) throw new InvalidDataException("An archive entry exceeds its declared length.");
                            file.Write(buffer, 0, count);
                            copied += count;
                            reporter.Report(15 + (int)(65L * copied / Math.Max(1, bytes)), "Preparing Cube-GPT application files...");
                        }
                        if (entryBytes != entry.Length) throw new InvalidDataException("An archive entry is incomplete.");
                        file.Flush(true);
                    }
                }
            }
        }

        private static string ParentRelative(string value)
        {
            int index = value.LastIndexOf('/');
            return index < 0 ? null : value.Substring(0, index);
        }

        private static void DeleteOwnStage(string stage, string apps)
        {
            if (stage == null || !String.Equals(Path.GetDirectoryName(stage), apps, StringComparison.OrdinalIgnoreCase) ||
                !Path.GetFileName(stage).StartsWith(".stage-", StringComparison.Ordinal)) return;
            try
            {
                AssertPlainAncestors(stage);
                if (Attributes(stage) == InvalidAttributes) return;
                PlainFiles(stage); // Refuse cleanup if an unexpected link appeared.
                Directory.Delete(Long(stage), true);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        // The caller serializes this operation with its application mutex.
        public static string Ensure(string exePath, string appRoot, Action<int, string> progress)
        {
            ValidateBuildInfo();
            appRoot = Full(appRoot);
            string apps = Full(Path.Combine(appRoot, "App"));
            string version = Full(Path.Combine(apps, BuildInfo.Version));
            string bundle = Full(Path.Combine(version, RootFolder));
            Reporter reporter = new Reporter(progress);
            AssertPlainAncestors(version);
            using (FileStream executable = new FileStream(Long(Full(exePath)), FileMode.Open, FileAccess.Read, FileShare.Read))
            using (BoundedStream payload = OpenPayload(executable))
            {
                uint attributes = Attributes(version);
                if (attributes != InvalidAttributes)
                {
                    if ((attributes & DirectoryAttribute) == 0) throw new UnsafeStoreException("The Cube-GPT application location is occupied by a file.");
                    PlainFiles(version); // Refuse even an otherwise unused link in the version container.
                    try
                    {
                        VerifyInternal(bundle, reporter, 0, 100);
                        reporter.Report(100, "Cube-GPT is ready.");
                        return bundle;
                    }
                    catch (InvalidDataException) { /* Restore from the authenticated embedded payload. */ }
                    catch (FileNotFoundException) { }
                    catch (DirectoryNotFoundException) { }
                }
                VerifyPayload(payload, reporter); // Complete trust check before touching an existing install.
                MakeDirectory(appRoot);
                MakeDirectory(apps);
                string stage = Full(Path.Combine(apps, ".stage-" + BuildInfo.Version + "-" + Guid.NewGuid().ToString("N")));
                string quarantine = null;
                try
                {
                    MakeDirectory(stage);
                    Extract(payload, stage, reporter);
                    string stagedBundle = Full(Path.Combine(stage, RootFolder));
                    VerifyInternal(stagedBundle, reporter, 80, 99);
                    AssertPlainAncestors(version);
                    if (Attributes(version) != InvalidAttributes)
                    {
                        PlainFiles(version);
                        quarantine = Full(Path.Combine(apps, ".quarantine-" + BuildInfo.Version + "-" + Guid.NewGuid().ToString("N")));
                        Directory.Move(Long(version), Long(quarantine));
                    }
                    try { Directory.Move(Long(stage), Long(version)); }
                    catch
                    {
                        if (quarantine != null && Attributes(version) == InvalidAttributes)
                            Directory.Move(Long(quarantine), Long(version));
                        throw;
                    }
                    stage = null;
                    reporter.Report(100, "Cube-GPT is ready.");
                    return bundle;
                }
                finally { DeleteOwnStage(stage, apps); }
            }
        }

        private sealed class BoundedStream : Stream
        {
            private readonly Stream source;
            private readonly long offset;
            private readonly long length;
            private long position;
            public BoundedStream(Stream value, long start, long size) { source = value; offset = start; length = size; }
            public override bool CanRead { get { return true; } }
            public override bool CanSeek { get { return true; } }
            public override bool CanWrite { get { return false; } }
            public override long Length { get { return length; } }
            public override long Position { get { return position; } set { Seek(value, SeekOrigin.Begin); } }
            public override int Read(byte[] buffer, int bufferOffset, int count)
            {
                if (count < 0 || bufferOffset < 0 || bufferOffset > buffer.Length - count) throw new ArgumentOutOfRangeException();
                int bounded = (int)Math.Min((long)count, length - position);
                if (bounded == 0) return 0;
                source.Position = checked(offset + position);
                int read = source.Read(buffer, bufferOffset, bounded);
                if (read == 0) throw new EndOfStreamException("The Cube-GPT executable payload is incomplete.");
                position += read;
                return read;
            }
            public override long Seek(long value, SeekOrigin origin)
            {
                long target;
                checked { target = origin == SeekOrigin.Begin ? value : origin == SeekOrigin.Current ? position + value : origin == SeekOrigin.End ? length + value : -1; }
                if (target < 0 || target > length) throw new IOException("The executable payload seek is outside its bounds.");
                position = target;
                return target;
            }
            public override void Flush() { }
            public override void SetLength(long value) { throw new NotSupportedException(); }
            public override void Write(byte[] buffer, int offset, int count) { throw new NotSupportedException(); }
        }
    }
}
