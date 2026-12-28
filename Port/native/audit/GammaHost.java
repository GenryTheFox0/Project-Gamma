// Compare compiled Windows routines with the title-specific local C++.
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import java.util.*;
import java.nio.file.*;
public class GammaHost extends GhidraScript {
 public void run() throws Exception {
   String[] args=getScriptArgs();
   Path out=Paths.get(args[0]);
   DecompInterface dc=new DecompInterface();
   dc.toggleCCode(true);
   dc.openProgram(currentProgram);
   try {
     for(String line:Files.readAllLines(out.resolve("targets.tsv"))){
       String[] v=line.split("\t");
       Address start=toAddr(Long.parseUnsignedLong(v[0],16));
       if(getInstructionAt(start)==null)disassemble(start);
       Function f=getFunctionAt(start);
       if(f==null)f=createFunction(start,v[1]);
       if(f==null){println("skipped: "+v[1]);continue;}
       DecompileResults result=dc.decompileFunction(f,15,monitor);
       if(result.decompileCompleted()){
          var text=result.getDecompiledFunction().getC();
          Files.writeString(out.resolve(v[1]+".c"),text);
          println("GAMMA "+v[0]+" "+v[1]+" "+text.length());
       }else println("skipped "+v[1]+" "+result.getErrorMessage());
     }
   } finally {dc.dispose();}
 }
}
