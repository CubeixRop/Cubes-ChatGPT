using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Collections.Generic;
using System.Text;
using System.Web.Script.Serialization;
using System.Management;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;
using System.Text.RegularExpressions;
using System.Windows.Forms;
[assembly: AssemblyTitle("Cube-GPT")]
[assembly: AssemblyProduct("Cube-GPT")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]
namespace CubeGpt {
  internal static class Program {
    [STAThread] static int Main(string[] args) {
      AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling",false);
      AppContext.SetSwitch("Switch.System.IO.BlockLongPaths",false);
      Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
      // Only the launcher is serialized. The application remains independent.
      using(var mutex=new Mutex(false,"Local\\CubeGPTLauncher-"+Environment.UserName.GetHashCode().ToString("x"))) {
        bool held=false;
        try {
          try {held=mutex.WaitOne(0);} catch(AbandonedMutexException){held=true;}
          if(!held){MessageBox.Show("Cube-GPT is already preparing to open. Please use its existing launch window.","Cube-GPT");return 0;}
          Application.Run(new LauncherForm(Array.IndexOf(args,"--change-key")>=0,Array.IndexOf(args,"--settings")>=0)); return 0;
        } catch(Exception){MessageBox.Show("Cube-GPT could not start. Please download a fresh copy from the company release page.","Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
        finally {if(held)mutex.ReleaseMutex();}
      }
    }
  }
  internal sealed class LauncherForm:Form {
    readonly Label heading=new Label(), description=new Label(), status=new Label(), keyLabel=new Label();
    readonly TextBox key=new TextBox(); readonly Button start=new Button(), change=new Button();
    readonly CheckBox fullAccess=new CheckBox();
    readonly ProgressBar progress=new ProgressBar();
    readonly string appRoot=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Cube-GPT");
    readonly string keyPath=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ChatGPT-Company-Xingchi","openai-api-key.dpapi");
    bool busy=false, allowClose=false, editing, settingsMode;
    public LauncherForm(bool changeKey,bool accessSettings) {
      settingsMode=accessSettings;
      Text="Cube-GPT"; ClientSize=new Size(580,330); FormBorderStyle=FormBorderStyle.FixedDialog;
      MaximizeBox=false; StartPosition=FormStartPosition.CenterScreen; BackColor=Color.FromArgb(247,249,247);
      Font=new Font("Segoe UI",10); Icon=SystemIcons.Application;
      heading.SetBounds(32,26,510,45);heading.Text="Cube-GPT";heading.Font=new Font("Segoe UI",25,FontStyle.Bold);heading.ForeColor=Color.FromArgb(25,79,65);
      description.SetBounds(34,83,510,46);description.Text="Enter your company API key to open the app.\nYour key is encrypted for your Windows account.";
      keyLabel.SetBounds(34,139,470,23);keyLabel.Text="API key";
      key.SetBounds(34,166,510,29);key.UseSystemPasswordChar=true;key.MaxLength=CredentialStore.MaximumKeyCharacters;
      start.SetBounds(354,218,190,40);start.Text="Open Cube-GPT";start.BackColor=Color.FromArgb(25,105,80);start.ForeColor=Color.White;start.FlatStyle=FlatStyle.Flat;
      change.SetBounds(34,218,160,40);change.Text="Change API key";
      progress.SetBounds(34,167,510,22);progress.Visible=false;
      fullAccess.SetBounds(34,148,510,29);fullAccess.Text="Allow full access (danger-full-access)";fullAccess.Visible=false;
      status.SetBounds(34,278,510,35);status.Font=new Font("Segoe UI",9);status.ForeColor=Color.FromArgb(75,90,83);
      Controls.AddRange(new Control[]{heading,description,keyLabel,key,start,change,fullAccess,progress,status});
      AcceptButton=start;start.Click+=async(s,e)=>{if(settingsMode)await BeginSettingsSave();else await BeginLaunch();};change.Click+=(s,e)=>ShowKeyEntry();
      if(settingsMode){
        Text="Cube-GPT Access Settings";heading.Text="Cube-GPT access settings";heading.Font=new Font("Segoe UI",20,FontStyle.Bold);
        description.Text="Choose how much local access Cube-GPT may use.\nFull access is required for unrestricted tools and commands.";
        key.Visible=false;keyLabel.Visible=false;change.Visible=false;fullAccess.Visible=true;start.Text="Save settings";start.SetBounds(354,218,190,40);
        editing=false;Shown+=async(s,e)=>await BeginSettingsLoad();
      } else {
        editing=changeKey||ProfileCredentials.NeedsInitialKey(ProfileCredentials.ConfigPath(Path.GetDirectoryName(keyPath)),keyPath);
        if(editing)ShowKeyEntry();else{key.Visible=false;keyLabel.Visible=false;description.Text="Opening your workspace. Your saved API key stays encrypted.";start.Text="Opening…";}
        Shown+=async(s,e)=>{if(!editing)await BeginLaunch();else key.Focus();};
      }
      FormClosing+=(s,e)=>{if(busy&&!allowClose){e.Cancel=true;status.Text="Please wait while Cube-GPT finishes preparing.";}};
    }
    void ShowKeyEntry(){if(busy)return;editing=true;key.Visible=true;keyLabel.Visible=true;progress.Visible=false;key.Clear();description.Text="Enter your company API key to open the app.\nYour key is encrypted for your Windows account.";start.Text="Open Cube-GPT";start.Enabled=true;key.Focus();}
    void Report(int value,string message){if(IsDisposed)return;BeginInvoke((Action)(()=>{progress.Value=Math.Max(0,Math.Min(100,value));status.Text=message;}));}
    async Task BeginLaunch() {
      if(busy)return;
      string replacement=null;
      if(editing){
        if(!CredentialStore.IsValidKey(key.Text)){status.Text="Enter an API key with no spaces or line breaks.";return;}
        replacement=key.Text;
        key.Clear();editing=false;
      }
      busy=true;start.Enabled=false;change.Enabled=false;key.Visible=false;keyLabel.Visible=false;progress.Visible=true;description.Text="Preparing Cube-GPT. First launch can take a few minutes.\nFuture launches check the app's integrity and signed updates.";
      try {
        await Task.Run(()=>{
          string source=Assembly.GetExecutingAssembly().Location;
          string installed=InstallLauncher(source);
          string bundle=BundleStore.Ensure(source,appRoot,Report);
          ProfileCredentials.PrepareLaunch(bundle,ProfileCredentials.ConfigPath(Path.GetDirectoryName(keyPath)),keyPath,replacement,()=>CompanyProcess.IsRunning(Path.GetDirectoryName(keyPath)));
          CreateShortcut(installed);
          Report(100,"Starting the app and checking for signed updates…");
          StartEngine(bundle,replacement!=null);
        });
        allowClose=true;Close();
      } catch(Exception error) {
        busy=false;start.Enabled=true;change.Enabled=true;progress.Visible=false;start.Text="Try again";
        status.Text="Cube-GPT did not open. You can retry or change your API key.";
        // Existing startup messages are static user-facing text; never show raw
        // process output, HTTP bodies, environment variables or credential values.
        if(error is CredentialRequiredException){editing=true;ShowKeyEntry();description.Text="This company profile needs an API key.\nYour key is encrypted for this Windows account.";status.Text="Enter the key for the selected Cube-GPT provider.";return;}
        if(error is CustomProfileException){key.Clear();editing=false;key.Visible=false;keyLabel.Visible=false;description.Text="This profile uses its existing provider credentials.\nThey have not been changed.";status.Text="Choose Try again to open with the selected provider.";}
        string message=error is StartupException?error.Message:"Cube-GPT could not prepare its files. Check free disk space and download a fresh EXE if this continues.";
        MessageBox.Show(this,message,"Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Warning);
      } finally {replacement=null;busy=false;}
    }
    async Task BeginSettingsLoad() {
      if(busy)return;
      busy=true;start.Enabled=false;fullAccess.Enabled=false;progress.Visible=true;
      try {
        bool full=false;
        await Task.Run(()=>{
          string source=Assembly.GetExecutingAssembly().Location;
          string installed=InstallLauncher(source);
          string bundle=BundleStore.Ensure(source,appRoot,Report);
          string config=ProfileCredentials.EnsureSettingsConfig(bundle,ProfileCredentials.ConfigPath(Path.GetDirectoryName(keyPath)));
          full=ProfileCredentials.GetAccessMode(bundle,config);
          CreateShortcut(installed);
        });
        fullAccess.Checked=full;fullAccess.Enabled=true;start.Enabled=true;progress.Visible=false;
        description.Text="Choose how much local access Cube-GPT may use.\nFull access is required for unrestricted tools and commands.";
        status.Text=full?"Full access is currently enabled.":"Standard access is currently enabled.";
      } catch(Exception error) {
        start.Enabled=true;fullAccess.Enabled=false;progress.Visible=false;
        status.Text="Access settings could not be loaded.";
        MessageBox.Show(this,error is StartupException?error.Message:"Cube-GPT could not prepare its settings.","Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Warning);
      } finally {busy=false;}
    }
    async Task BeginSettingsSave() {
      if(busy||!fullAccess.Enabled)return;
      if(MessageBox.Show(this,fullAccess.Checked?"Full access allows unrestricted local tools and commands. Continue?":"Use standard workspace access for this profile?","Cube-GPT access settings",MessageBoxButtons.OKCancel,MessageBoxIcon.Warning)!=DialogResult.OK)return;
      busy=true;start.Enabled=false;fullAccess.Enabled=false;progress.Visible=true;
      try {
        await Task.Run(()=>{
          string source=Assembly.GetExecutingAssembly().Location;
          string installed=InstallLauncher(source);
          string bundle=BundleStore.Ensure(source,appRoot,Report);
          if(CompanyProcess.IsRunning(Path.GetDirectoryName(keyPath)))throw new SettingsFailure("Close Cube-GPT completely before changing access settings. Your profile has not changed.");
          string config=ProfileCredentials.EnsureSettingsConfig(bundle,ProfileCredentials.ConfigPath(Path.GetDirectoryName(keyPath)));
          ProfileCredentials.ApplyAccessMode(bundle,config,fullAccess.Checked?"full":"standard");
          CreateShortcut(installed);
        });
        progress.Visible=false;fullAccess.Enabled=true;start.Enabled=true;status.Text=fullAccess.Checked?"Full access is enabled for this profile.":"Standard access is enabled for this profile.";
      } catch(Exception error) {
        progress.Visible=false;fullAccess.Enabled=true;start.Enabled=true;status.Text="Access settings were not changed.";
        MessageBox.Show(this,error is StartupException?error.Message:"Cube-GPT could not save access settings. Your profile has not changed.","Cube-GPT",MessageBoxButtons.OK,MessageBoxIcon.Warning);
      } finally {busy=false;}
    }
    string InstallLauncher(string source) {
      Directory.CreateDirectory(appRoot);AssertPlainParents(appRoot);
      string target=Path.Combine(appRoot,"Cube-GPT.exe");
      if(String.Equals(Path.GetFullPath(source),Path.GetFullPath(target),StringComparison.OrdinalIgnoreCase))return target;
      Report(0,"Setting up your Cube-GPT app shortcut…");
      string temp=target+".new-"+Guid.NewGuid().ToString("N");
      try {
        using(var input=File.OpenRead(source))using(var output=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){input.CopyTo(output,1024*1024);output.Flush(true);}
        if(File.Exists(target)){if((File.GetAttributes(target)&FileAttributes.ReparsePoint)!=0)throw new IOException();File.Replace(temp,target,null);}else File.Move(temp,target);
      } finally {if(File.Exists(temp))File.Delete(temp);}
      return target;
    }
    static void AssertPlainParents(string path){for(string p=Path.GetFullPath(path);!String.IsNullOrEmpty(p);p=Path.GetDirectoryName(p)){if((Directory.Exists(p)||File.Exists(p))&&(File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)throw new IOException("Reparse ancestor");}}
    void CreateShortcut(string exe) {
      SaveShortcut(exe,"Cube-GPT.lnk","","Open Cube-GPT");
      SaveShortcut(exe,"Change Cube-GPT API key.lnk","--change-key","Change your Cube-GPT API key");
      SaveShortcut(exe,"Cube-GPT Access Settings.lnk","--settings","Change Cube-GPT access settings");
    }
    void SaveShortcut(string exe,string filename,string arguments,string descriptionText) {
      object shell=null,link=null;
      try {
        Type shellType=Type.GetTypeFromProgID("WScript.Shell");shell=Activator.CreateInstance(shellType);
        string path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),filename);
        AssertPlainParents(Path.GetDirectoryName(path));
        if(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)return;
        link=shellType.InvokeMember("CreateShortcut",BindingFlags.InvokeMethod,null,shell,new object[]{path});
        foreach(var pair in new[]{new[]{"TargetPath",exe},new[]{"Arguments",arguments},new[]{"WorkingDirectory",appRoot},new[]{"Description",descriptionText},new[]{"IconLocation",exe+",0"}})link.GetType().InvokeMember(pair[0],BindingFlags.SetProperty,null,link,new object[]{pair[1]});
        link.GetType().InvokeMember("Save",BindingFlags.InvokeMethod,null,link,null);
      } catch { /* A company policy can disable desktop shortcuts; the EXE still opens. */ }
      finally{if(link!=null)Marshal.FinalReleaseComObject(link);if(shell!=null)Marshal.FinalReleaseComObject(shell);}
    }
    void StartEngine(string bundle,bool importLegacyKey=false) {
      string powershell=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"WindowsPowerShell","v1.0","powershell.exe");
      var psi=new ProcessStartInfo(powershell,"-NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File \""+Path.Combine(bundle,"Start-Company.ps1")+"\""+(importLegacyKey?" -ImportLegacyKey":""));
      psi.WorkingDirectory=bundle;psi.UseShellExecute=false;psi.CreateNoWindow=true;psi.WindowStyle=ProcessWindowStyle.Hidden;psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;psi.RedirectStandardInput=true;
      // The saved DPAPI key is read by the existing launcher. Never put an API
      // key in command arguments, logs, source, global environment or this EXE.
      using(var process=new Process()){
        process.StartInfo=psi;
        process.OutputDataReceived+=(s,e)=>{if(e.Data!=null){string t=e.Data;if(t.StartsWith("Preparing the bundled runtime"))Report(100,"Preparing your local runtime…");else if(t.StartsWith("Updated the Cube-GPT connection"))Report(100,"Updating local connection settings…");}};
        process.ErrorDataReceived+=(s,e)=>{};
        process.Start();process.StandardInput.Close();process.BeginOutputReadLine();process.BeginErrorReadLine();process.WaitForExit();
        if(process.ExitCode!=0)throw new StartupException("Cube-GPT could not open. Check your API key and network connection, then try again. If you chose Change API key while the app was open, close the app first. Your chats have not been removed.");
      }
    }
  }
  // Inspect authentication with the same TOML parser used by Start-Company.
  // Only metadata crosses this process boundary; never echo profile credentials.
  internal static class ProfileCredentials {
    internal static string ConfigPath(string companyData){return Path.Combine(companyData,"Home",".codex","config.toml");}
    internal static bool HasKeyLibrary(string keyPath){
      string library=Path.Combine(Path.GetDirectoryName(keyPath),"api-keys.dpapi");
      try {
        for(string p=library;!String.IsNullOrEmpty(p);p=Path.GetDirectoryName(p))
          if((File.Exists(p)||Directory.Exists(p))&&(File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)return false;
          return File.Exists(library)&&new FileInfo(library).Length>0&&new FileInfo(library).Length<=16777216;
      } catch {return false;}
    }
    internal static bool HasLegacyKey(string keyPath) {
      return CredentialStore.HasUsableKey(keyPath)||CredentialStore.HasUsableKey(Path.Combine(Path.GetDirectoryName(keyPath),"xingchi-key.dpapi"));
    }
    internal static bool NeedsInitialKey(string config,string keyPath){return !File.Exists(config)&&!HasLegacyKey(keyPath)&&!HasKeyLibrary(keyPath);}
    internal static string EnsureSettingsConfig(string bundle,string config) {
      string parent=Path.GetDirectoryName(config);if(String.IsNullOrEmpty(parent))throw new StartupException("The profile configuration location is invalid.");
      Directory.CreateDirectory(parent);
      if(!File.Exists(config))File.Copy(Path.Combine(bundle,"company-config.toml"),config);
      return config;
    }
    internal static bool GetAccessMode(string bundle,string config) {
      string python=Path.Combine(bundle,"primary-runtime","dependencies","python","python.exe");
      const string code="import json,sys,tomllib\np=json.load(sys.stdin)\nwith open(p['config'],'rb') as f: d=tomllib.load(f)\nsys.stdout.write('full' if d.get('sandbox_mode')=='danger-full-access' else 'standard')\n";
      string encoded=Convert.ToBase64String(Encoding.UTF8.GetBytes(code));
      var psi=new ProcessStartInfo(python,"-I -c \"import base64;exec(base64.b64decode('"+encoded+"'))\"");
      psi.UseShellExecute=false;psi.CreateNoWindow=true;psi.WindowStyle=ProcessWindowStyle.Hidden;psi.RedirectStandardInput=true;psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;
      using(var process=new Process()) {
        process.StartInfo=psi;process.Start();var output=process.StandardOutput.ReadToEndAsync();var errors=process.StandardError.ReadToEndAsync();
        process.StandardInput.Write(new JavaScriptSerializer().Serialize(new {config=config}));process.StandardInput.Close();
        if(!process.WaitForExit(20000)){try{process.Kill();}catch{}throw new StartupException("The profile access setting could not be read. No settings were changed.");}
        string result=output.GetAwaiter().GetResult();errors.GetAwaiter().GetResult();
        if(process.ExitCode!=0||(result.Trim()!="full"&&result.Trim()!="standard"))throw new StartupException("The profile access setting could not be read. No settings were changed.");
        return result.Trim()=="full";
      }
    }
    internal static void ApplyAccessMode(string bundle,string config,string mode) {
      if(mode!="full"&&mode!="standard")throw new StartupException("The requested access setting is invalid. Your profile has not changed.");
      string powershell=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"WindowsPowerShell","v1.0","powershell.exe");
      const string script="$ErrorActionPreference='Stop';try {$p=[Console]::In.ReadToEnd()|ConvertFrom-Json;. (Join-Path $p.Bundle 'Company-ProfileRepair.ps1');$r=Update-CompanyProfileConfig -ConfigPath $p.Config -PythonPath (Join-Path $p.Bundle 'primary-runtime\\dependencies\\python\\python.exe') -AccessMode $p.Mode;[Console]::Out.Write((@{Changed=[bool]$r.Changed;AccessModeStatus=[string]$r.AccessModeStatus}|ConvertTo-Json -Compress))}catch {exit 1}";
      var psi=new ProcessStartInfo(powershell,"-NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -EncodedCommand "+Convert.ToBase64String(Encoding.Unicode.GetBytes(script)));
      psi.UseShellExecute=false;psi.CreateNoWindow=true;psi.WindowStyle=ProcessWindowStyle.Hidden;psi.RedirectStandardInput=true;psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;
      using(var process=new Process()) {
        process.StartInfo=psi;process.Start();var output=process.StandardOutput.ReadToEndAsync();var errors=process.StandardError.ReadToEndAsync();
        process.StandardInput.Write(new JavaScriptSerializer().Serialize(new {Bundle=bundle,Config=config,Mode=mode}));process.StandardInput.Close();
        if(!process.WaitForExit(35000)){try{process.Kill();}catch{}throw new StartupException("The access setting could not be saved. Your profile has not changed.");}
        string json=output.GetAwaiter().GetResult();errors.GetAwaiter().GetResult();
        if(process.ExitCode!=0)throw new StartupException("The access setting could not be saved. Your profile has not changed.");
        try {
          var result=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(json);
          if(result==null||!result.ContainsKey("AccessModeStatus")||(string)result["AccessModeStatus"]!=(mode=="full"?"FullAccess":"StandardAccess"))throw new FormatException();
        } catch { throw new StartupException("The access setting could not be saved. Your profile has not changed."); }
      }
    }
    internal static bool IsManaged(string bundle,string config) {
      if(!File.Exists(config))config=Path.Combine(bundle,"company-config.toml"); // A new profile receives the managed template.
      const string script="$ErrorActionPreference='Stop';try {$p=[Console]::In.ReadToEnd()|ConvertFrom-Json;. (Join-Path $p.Bundle 'Company-ProfileRepair.ps1');$i=$null;try {$i=Get-CompanyProfileProvider -ConfigPath $p.Config -PythonPath (Join-Path $p.Bundle 'primary-runtime\\dependencies\\python\\python.exe');[Console]::Out.Write((@{Applies=[bool]$i.Applies;AuthKind=[string]$i.AuthKind;EnvKey=[string]$i.EnvKey}|ConvertTo-Json -Compress))}finally {if($i -and $i.SecureKey){$i.SecureKey.Dispose()}}}catch {exit 1}";
      string powershell=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"WindowsPowerShell","v1.0","powershell.exe");
      var psi=new ProcessStartInfo(powershell,"-NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -EncodedCommand "+Convert.ToBase64String(Encoding.Unicode.GetBytes(script)));
      psi.UseShellExecute=false;psi.CreateNoWindow=true;psi.WindowStyle=ProcessWindowStyle.Hidden;psi.RedirectStandardInput=true;psi.RedirectStandardOutput=true;psi.RedirectStandardError=true;
      using(var process=new Process()) {
        process.StartInfo=psi;process.Start();
        var output=process.StandardOutput.ReadToEndAsync();var errors=process.StandardError.ReadToEndAsync();
        process.StandardInput.Write(new JavaScriptSerializer().Serialize(new {Bundle=bundle,Config=config}));process.StandardInput.Close();
        if(!process.WaitForExit(35000)){try{process.Kill();}catch{}throw ValidationFailure();}
        string json=output.GetAwaiter().GetResult();errors.GetAwaiter().GetResult();
        if(process.ExitCode!=0)throw ValidationFailure();
        try {
          var info=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(json);
          if(info==null||!info.ContainsKey("Applies")||!(info["Applies"] is bool)||!info.ContainsKey("AuthKind")||!(info["AuthKind"] is string)||!info.ContainsKey("EnvKey")||!(info["EnvKey"] is string))throw new FormatException();
          return (bool)info["Applies"]&&((string)info["AuthKind"]=="Missing"||((string)info["AuthKind"]=="Environment"&&((string)info["EnvKey"]=="OPENAI_API_KEY"||(string)info["EnvKey"]=="XINGCHI_API_KEY")));
        }catch {throw ValidationFailure();}
      }
    }
    static StartupException ValidationFailure(){return new StartupException("The selected provider credentials could not be checked. Your saved key has not changed. Check the profile configuration and try again.");}
    internal static void PrepareLaunch(string bundle,string config,string keyPath,string value,Func<bool> isRunning) {
      bool managed=IsManaged(bundle,config);
      if(value!=null&&!managed)throw new CustomProfileException();
      // An intentionally empty/disabled pool must still open the in-app manager.
      // The broker validates/decrypts the library and never silently remigrates a
      // deleted credential from the retained legacy single-key file.
      if(managed&&value==null&&!HasLegacyKey(keyPath)&&!HasKeyLibrary(keyPath))throw new CredentialRequiredException();
      if(value!=null){
        if(isRunning())throw new StartupException("Close Cube-GPT completely, then save your new API key. Your saved key has not changed.");
        CredentialStore.Save(keyPath,value);
      }
    }
  }
  internal sealed class CredentialRequiredException:Exception{}
  internal sealed class CustomProfileException:StartupException{public CustomProfileException():base("This profile uses custom provider credentials. Your configuration and saved API key have not changed. Update the selected provider credentials in its configuration, or choose Try again to open with its existing credentials.") {}}
  internal sealed class SettingsFailure:StartupException{public SettingsFailure(string message):base(message) {}}
  public static class CompanyProcess {
    public static bool Matches(string executable,string command,string companyData) {
      if(Regex.IsMatch(command??"",@"(?i)(?:^|\s)--type(?:=|\s|$)"))return false;
      var match=Regex.Match(command??"", "(?i)(?:^|\\s)--user-data-dir(?:=|\\s+)(?:\"([^\"]+)\"|([^\\s\"]+))(?=\\s|$)");
      if(match.Success){try{return String.Equals(Path.GetFullPath(match.Groups[1].Success?match.Groups[1].Value:match.Groups[2].Value).TrimEnd('\\'),Path.GetFullPath(Path.Combine(companyData,"Profile")).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase);}catch{return false;}}
      if(String.IsNullOrEmpty(executable))return true; // An unreadable process cannot safely be ruled out.
      return Path.GetFullPath(executable).StartsWith(Path.GetFullPath(companyData).TrimEnd('\\')+"\\",StringComparison.OrdinalIgnoreCase);
    }
    public static bool IsRunning(string companyData) {
      var processes=Process.GetProcessesByName("ChatGPT");bool found=processes.Length>0;foreach(var process in processes)process.Dispose();if(!found)return false;
      using(var search=new ManagementObjectSearcher("SELECT ExecutablePath, CommandLine FROM Win32_Process WHERE Name='ChatGPT.exe'"))
      using(var rows=search.Get()){foreach(ManagementObject row in rows)using(row){if(Matches(row["ExecutablePath"] as string,row["CommandLine"] as string,companyData))return true;}}
      return false;
    }
  }
  internal class StartupException:Exception{public StartupException(string message):base(message){}}
}
