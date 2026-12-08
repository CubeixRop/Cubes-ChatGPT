using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;
public static class FakeCodex {
    static JavaScriptSerializer J = new JavaScriptSerializer();
    static bool failed;
    static int serial;
    static List<Tuple<string,string>> held = new List<Tuple<string,string>>();
    static object Get(Dictionary<string,object> d,string k) { object v; return d != null && d.TryGetValue(k,out v) ? v : null; }
    static void Emit(object x) { Console.WriteLine(J.Serialize(x)); Console.Out.Flush(); }
    static object Turn(string id,string status,bool compact) { return new { id=id,status=status,items=compact ? new object[] { new { id="compact-item",type="contextCompaction" } } : new object[0] }; }
    static void Finish(string thread,string turn,bool compact) {
        if(compact) {
            Emit(new { method="item/completed",@params=new { threadId=thread,turnId=turn,item=new { id="compact-item",type="contextCompaction" } } });
            Emit(new { method="thread/compacted",@params=new { threadId=thread,turnId=turn } });
        }
        Emit(new { method="turn/completed",@params=new { threadId=thread,turn=Turn(turn,"completed",compact) } });
    }
    public static int Main(string[] args) {
        Console.InputEncoding=new UTF8Encoding(false); Console.OutputEncoding=new UTF8Encoding(false);
        if(Array.IndexOf(args,"--echo-stdin")>=0) { string echo; while((echo=Console.ReadLine())!=null) { Console.WriteLine(echo); Console.Out.Flush(); } return 0; }
        if(Array.IndexOf(args,"app-server")<0 || Array.IndexOf(args,"daemon")>=0 || Array.IndexOf(args,"proxy")>=0 || Array.IndexOf(args,"--print-startup-config")>=0) { Emit(new { args=args }); return Array.IndexOf(args,"--exit17")>=0 ? 17 : 0; }
        string line;
        while((line=Console.ReadLine())!=null) {
            string log=Environment.GetEnvironmentVariable("COMPANY_FAKE_LOG"); if(log!=null) File.AppendAllText(log,line+"\n");
            var m=J.DeserializeObject(line) as Dictionary<string,object>;
            string method=Convert.ToString(Get(m,"method"));
            var p=Get(m,"params") as Dictionary<string,object>; object id=Get(m,"id");
            string thread=Convert.ToString(Get(p,"threadId"));
            if(method=="initialize") Emit(new { id=id,result=new { userAgent="fake" } });
            else if(method=="turn/start") {
                string turn=Convert.ToString(Get(p,"testTurnId")); if(turn=="")turn="turn-"+(++serial);
                Emit(new { method="turn/started",@params=new { threadId=thread,turn=Turn(turn,"inProgress",false) } });
                if(Environment.GetEnvironmentVariable("COMPANY_FAKE_LATE_RESPONSE")!="1") Emit(new { id=id,result=new { turn=Turn(turn,"inProgress",false) } });
                string status=Convert.ToString(Get(p,"testStatus"));
                if(status=="hold") { }
                else if(status!="" && Get(p,"testError")!=null) Emit(new { method="turn/completed",@params=new { threadId=thread,turn=new { id=turn,status=status,items=new object[0],error=Get(p,"testError") } } });
                else if(status!="") Emit(new { method="turn/completed",@params=new { threadId=thread,turn=Turn(turn,status,false) } });
                else Finish(thread,turn,false);
                if(Environment.GetEnvironmentVariable("COMPANY_FAKE_DUPLICATE")=="1") Finish(thread,turn,false);
                if(Environment.GetEnvironmentVariable("COMPANY_FAKE_LATE_RESPONSE")=="1") Emit(new { id=id,result=new { turn=Turn(turn,"inProgress",false) } });
            }
            else if(method=="thread/compact/start") {
                string mode=Environment.GetEnvironmentVariable("COMPANY_FAKE_COMPACT");
                if(mode=="fail-once"&&!failed) { failed=true; Emit(new { id=id,error=new { code=-32000,message="Synthetic compaction failure" } }); continue; }
                string turn="internal-"+(++serial);
                Emit(new { method="turn/started",@params=new { threadId=thread,turn=Turn(turn,"inProgress",true) } });
                Emit(new { id=id,result=new {} });
                if(mode=="hold" || (mode=="hold-fail-once"&&!failed)) { held.Add(Tuple.Create(thread,turn)); if(mode=="hold-fail-once")failed=true; }
                else Finish(thread,turn,true);
            }
            else if(method=="test/release") {
                foreach(var x in held) {
                    if(Environment.GetEnvironmentVariable("COMPANY_FAKE_COMPACT")=="hold-fail-once") Emit(new { method="turn/completed",@params=new { threadId=x.Item1,turn=Turn(x.Item2,"failed",false) } });
                    else Finish(x.Item1,x.Item2,true);
                }
                held.Clear(); Emit(new { id=id,result=new {} });
            }
            else if(method=="test/event") { Emit(Get(p,"event")); Emit(new { id=id,result=new {} }); }
            else if(method=="thread/resume") Emit(new { id=id,result=new { thread=new { id=thread,turns=Get(p,"testTurns") ?? new object[0] } } });
            else if(id!=null) Emit(new { id=id,result=new { method=method,@params=p } });
        }
        return 0;
    }
}
