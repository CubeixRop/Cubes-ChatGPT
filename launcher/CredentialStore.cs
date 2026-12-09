using System;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace CubeGpt
{
    // Format-compatible with Windows PowerShell 5.1 ConvertFrom-SecureString
    // without -Key: lowercase hexadecimal DPAPI-protected UTF-16LE bytes.
    public static class CredentialStore
    {
        public const int MaximumKeyCharacters = 8192;
        private const int MaximumStoredBytes = 131072;
        private static readonly Encoding StrictUnicode = new UnicodeEncoding(false, false, true);
        private static readonly Encoding Utf8NoBom = new UTF8Encoding(false, true);

        public static bool IsValidKey(string value)
        {
            if (String.IsNullOrEmpty(value) || value.Length > MaximumKeyCharacters) return false;
            for (int i = 0; i < value.Length; i++)
                if (Char.IsWhiteSpace(value[i]) || Char.IsControl(value[i])) return false;
            try { StrictUnicode.GetByteCount(value); return true; }
            catch (EncoderFallbackException) { return false; }
        }

        public static bool HasUsableKey(string path)
        {
            byte[] encrypted = null;
            byte[] clear = null;
            char[] characters = null;
            try
            {
                string fullPath = Path.GetFullPath(path);
                AssertPlainParents(fullPath);
                if (!File.Exists(fullPath)) return false;
                AssertPlainFile(fullPath);
                long size = new FileInfo(fullPath).Length;
                if (size < 2 || size > MaximumStoredBytes) return false;
                // Older company launchers wrote a harmless trailing newline.
                string hex = File.ReadAllText(fullPath, Utf8NoBom).Trim();
                if (hex.Length < 2 || (hex.Length & 1) != 0 || hex.Length > MaximumStoredBytes) return false;
                encrypted = new byte[hex.Length / 2];
                for (int i = 0; i < encrypted.Length; i++)
                {
                    byte value;
                    if (!Byte.TryParse(hex.Substring(i * 2, 2), NumberStyles.AllowHexSpecifier,
                        CultureInfo.InvariantCulture, out value)) return false;
                    encrypted[i] = value;
                }
                clear = ProtectedData.Unprotect(encrypted, null, DataProtectionScope.CurrentUser);
                if (clear.Length < 2 || clear.Length > MaximumKeyCharacters * 2 || (clear.Length & 1) != 0) return false;
                characters = StrictUnicode.GetChars(clear);
                if (characters.Length < 1 || characters.Length > MaximumKeyCharacters) return false;
                for (int i = 0; i < characters.Length; i++)
                    if (Char.IsWhiteSpace(characters[i]) || Char.IsControl(characters[i])) return false;
                return true;
            }
            catch (Exception) { return false; }
            finally
            {
                if (encrypted != null) Array.Clear(encrypted, 0, encrypted.Length);
                if (clear != null) Array.Clear(clear, 0, clear.Length);
                if (characters != null) Array.Clear(characters, 0, characters.Length);
            }
        }

        public static void Save(string path, string value)
        {
            if (!IsValidKey(value))
                throw new ArgumentException("Enter a nonempty API key with no spaces, line breaks or control characters.", "value");
            string fullPath = Path.GetFullPath(path);
            string parent = Path.GetDirectoryName(fullPath);
            if (String.IsNullOrEmpty(parent)) throw new IOException("The credential location is invalid.");
            AssertPlainParents(fullPath);
            Directory.CreateDirectory(parent);
            AssertPlainParents(fullPath);
            AssertPlainFile(fullPath);
            string temporary = fullPath + "." + Guid.NewGuid().ToString("N") + ".tmp";
            byte[] clear = null;
            byte[] encrypted = null;
            byte[] encoded = null;
            try
            {
                clear = StrictUnicode.GetBytes(value);
                encrypted = ProtectedData.Protect(clear, null, DataProtectionScope.CurrentUser);
                StringBuilder hex = new StringBuilder(encrypted.Length * 2);
                for (int i = 0; i < encrypted.Length; i++)
                    hex.Append(encrypted[i].ToString("x2", CultureInfo.InvariantCulture));
                encoded = Utf8NoBom.GetBytes(hex.ToString());
                using (FileStream stream = new FileStream(temporary, FileMode.CreateNew,
                    FileAccess.Write, FileShare.None))
                {
                    stream.Write(encoded, 0, encoded.Length);
                    stream.Flush(true);
                }
                AssertPlainParents(fullPath);
                AssertPlainFile(fullPath);
                if (File.Exists(fullPath)) File.Replace(temporary, fullPath, null);
                else File.Move(temporary, fullPath);
            }
            finally
            {
                if (clear != null) Array.Clear(clear, 0, clear.Length);
                if (encrypted != null) Array.Clear(encrypted, 0, encrypted.Length);
                if (encoded != null) Array.Clear(encoded, 0, encoded.Length);
                if (File.Exists(temporary)) File.Delete(temporary);
            }
        }

        private static void AssertPlainFile(string path)
        {
            if (File.Exists(path) || Directory.Exists(path))
            {
                FileAttributes attributes = File.GetAttributes(path);
                if ((attributes & (FileAttributes.ReparsePoint | FileAttributes.Directory)) != 0)
                    throw new IOException("The credential file must be a regular file.");
            }
        }

        private static void AssertPlainParents(string path)
        {
            string current = Path.GetDirectoryName(path);
            while (!String.IsNullOrEmpty(current))
            {
                if (Directory.Exists(current))
                {
                    if ((File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0)
                        throw new IOException("The credential directory cannot be a link.");
                }
                else if (File.Exists(current)) throw new IOException("The credential directory is occupied by a file.");
                string next = Path.GetDirectoryName(current);
                if (String.Equals(next, current, StringComparison.OrdinalIgnoreCase)) break;
                current = next;
            }
        }
    }
}
