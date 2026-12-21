using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;
[assembly: AssemblyTitle("HelloNeko Studio V0.41")]
[assembly: AssemblyVersion("0.41.0.0")]
class Launcher {
 [STAThread] static int Main() {
  try {
   string home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"HelloNeko","Studio");
   string bin=Path.Combine(home,"V0.41-BUILDID");
   Directory.CreateDirectory(home);
   if(!Directory.Exists(bin)){
    string temp=Path.Combine(home,"unpack-"+Guid.NewGuid().ToString("N"));
    Directory.CreateDirectory(temp);
    using(Stream input=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
    using(ZipArchive arc=new ZipArchive(input,ZipArchiveMode.Read)){
     foreach(ZipArchiveEntry e in arc.Entries){
      string dest=Path.GetFullPath(Path.Combine(temp,e.FullName));
      if(!dest.StartsWith(temp+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException();
      Directory.CreateDirectory(Path.GetDirectoryName(dest));
      e.ExtractToFile(dest);
     }
    }
    try{Directory.Move(temp,bin);}catch(IOException){if(!Directory.Exists(bin))throw;}
   }
   var start=new ProcessStartInfo(Path.Combine(bin,"runtime","python.exe"),"-B -X utf8 -m neko_sandbox.server --port 18768 --data \""+Path.Combine(home,"data")+"\" --open");
   start.WorkingDirectory=Path.Combine(bin,"app");
   start.UseShellExecute=false;
   start.CreateNoWindow=true;
   start.RedirectStandardError=true;
   start.RedirectStandardOutput=true;
   using(var p=Process.Start(start)){
    p.OutputDataReceived+=(o,e)=>{};
    p.BeginOutputReadLine();
    string err=p.StandardError.ReadToEnd();
    p.WaitForExit();
    if(p.ExitCode!=0) throw new Exception(err.Length>1200?err.Substring(err.Length-1200):err);
   }
   return 0;
  } catch(Exception e){MessageBox.Show("HelloNeko Studio V0.41\n"+e.Message,"HelloNeko",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
 }
}
