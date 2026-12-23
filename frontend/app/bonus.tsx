"use client";

import { useState, useRef, useEffect } from "react";
import { Mic, Square, Volume2, Users, ShieldCheck } from "lucide-react";

export type Diner = { diet: string; allergens: string[] };
export type Notice = { level: string; text: string };

export function GroupForm({ send, busy, allergens }: {
  send: (command: string, label: string) => void; busy: boolean; allergens: string[];
}) {
  const [diners, set] = useState<Diner[]>(Array.from({length: 3}, () => ({diet: "veg", allergens: []})));
  const [budget, cap] = useState("600");
  function edit(i: number, patch: Partial<Diner>) {
    set(ds => ds.map((d,j) => j === i ? {...d, ...patch} : d));
  }
  return <details className="group-box">
    <summary><Users size={17}/> Group order <small>2–6 diners</small></summary>
    <form onSubmit={e => {
      e.preventDefault();
      send("/group " + JSON.stringify({budget: Number(budget), diners}),
        "Group of " + diners.length + " · ₹" + budget + " total · " + diners.map(d => d.diet).join(", "));
      e.currentTarget.closest("details")?.removeAttribute("open");
    }}>
      <p>Lowest total for one different dish each, from one open restaurant. All allergies apply to everyone. Your profile limits still apply.</p>
      <label>Shared budget (₹)<input type="number" required min="1" max="1000000" value={budget} onChange={e => cap(e.target.value)}/></label>
      {diners.map((d,i) => <div key={i} className="diner">
        <label>Diner {i+1}<select value={d.diet} onChange={e => edit(i,{diet:e.target.value})}>
          {["veg","eggetarian","jain","nonveg","unspecified"].map(v => <option key={v}>{v}</option>)}
        </select></label>
        <div className="bonus-row">{allergens.map(a => <button key={a} type="button" className="choice-chip"
          aria-label={"Exclude "+a+" for diner "+(i+1)} aria-pressed={d.allergens.includes(a)}
          onClick={() => edit(i,{allergens:d.allergens.includes(a)?d.allergens.filter(x=>x!==a):[...d.allergens,a]})}>
          {d.allergens.includes(a) ? "Exclude " : ""}{a.replace("_"," ")}</button>)}</div>
      </div>)}
      <div className="bonus-row">
        <button className="choice-chip" type="button" disabled={diners.length===6} onClick={()=>set([...diners,{diet:"veg",allergens:[]}])}>+ Diner</button>
        <button className="choice-chip" type="button" disabled={diners.length===2} onClick={()=>set(diners.slice(0,-1))}>− Diner</button>
        <button className="primary" disabled={busy}>Build & preview</button>
      </div>
    </form>
  </details>;
}

export function Safety({ notices, diet, allergens, budget, total }: {
  notices: Notice[]; diet: string; allergens: string[]; budget: number|null; total: number;
}) {
  return <section className="safety">
    <h3><ShieldCheck size={18}/> Live safety checks</h3>
    <p>Profile · {diet} · {allergens.length ? "Exclude "+allergens.join(", ") : "No saved allergens"}</p>
    <p>Cart ₹{total} {budget !== null && " / ₹"+budget}</p>
    {budget !== null && <progress max={budget} value={total}/>}
    <ol aria-live="polite">{notices.length ? notices.map((n,i)=><li key={i} className={n.level}>{n.text}</li>) :
      <li>Waiting for tool activity</li>}</ol>
    <small>Recent checks · Based on listed allergens</small>
  </section>;
}

async function wav(blob: Blob) {
  const ctx = new AudioContext();
  try {
    const decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
    const offline = new OfflineAudioContext(1, Math.ceil(decoded.duration*16000), 16000);
    const src = offline.createBufferSource();
    src.buffer = decoded;
    src.connect(offline.destination);
    src.start();
    const pcm = (await offline.startRendering()).getChannelData(0);
    const data = new DataView(new ArrayBuffer(44 + pcm.length*2));
    const put = (i:number,s:string) => [...s].forEach((c,j)=>data.setUint8(i+j,c.charCodeAt(0)));
    put(0,"RIFF"); data.setUint32(4,36+pcm.length*2,true); put(8,"WAVEfmt ");
    data.setUint32(16,16,true); data.setUint16(20,1,true); data.setUint16(22,1,true);
    data.setUint32(24,16000,true); data.setUint32(28,32000,true);
    data.setUint16(32,2,true); data.setUint16(34,16,true); put(36,"data");
    data.setUint32(40,pcm.length*2,true);
    pcm.forEach((x,i)=>data.setInt16(44+i*2,Math.max(-1,Math.min(1,x))*32767,true));
    return new Blob([data.buffer],{type:"audio/wav"});
  } finally { await ctx.close(); }
}

export function Voice({ draft, busy, reply }: {draft:(s:string)=>void; busy:boolean; reply:string}) {
  const [lang, language] = useState("en");
  const [status, show] = useState("");
  const [review, edit] = useState("");
  const [phase, change] = useState("idle");
  const current = useRef<MediaRecorder|null>(null);
  const active = useRef(true);
  useEffect(()=>{
    active.current=true;
    return ()=>{
      active.current=false;
      current.current?.stream.getTracks().forEach(t=>t.stop());
      window.speechSynthesis?.cancel();
    };
  },[]);
  async function record() {
    if (current.current?.state==="recording") { current.current.stop(); return; }
    change("starting");
    show("");
    let stream: MediaStream|undefined;
    try {
      window.speechSynthesis?.cancel();
      stream=await navigator.mediaDevices.getUserMedia({audio:true});
      if(!active.current){stream.getTracks().forEach(t=>t.stop()); return;}
      const rec=new MediaRecorder(stream);
      current.current=rec;
      const parts:Blob[]=[];
      rec.ondataavailable=e=>parts.push(e.data);
      rec.onstop=async()=>{
        clearTimeout(timer);
        rec.stream.getTracks().forEach(t=>t.stop());
        if(!active.current) return;
        change("working");
        try {
          const res=await fetch("/api/gateway/api/genie/transcribe?language="+lang,
            {method:"POST", body:await wav(new Blob(parts,{type:rec.mimeType}))});
          const data=await res.json();
          if(!res.ok) throw Error(data.detail || "Transcription failed");
          show("Heard “"+data.transcript+"”");
          edit(data.english);
        } catch(err){show((err as Error).message);}
        finally {change("idle");}
      };
      rec.start();
      change("recording");
      const timer=setTimeout(()=>{if(rec.state==="recording")rec.stop();},20000);
    } catch {
      stream?.getTracks().forEach(t=>t.stop());
      show("Microphone unavailable. Allow access on HTTPS or localhost, or type below.");
      change("idle");
    }
  }
  return <div className="voice">
    <div className="bonus-row">
      <select aria-label="Voice language" value={lang} disabled={phase!=="idle"} onChange={e=>language(e.target.value)}>
        <option value="en">English</option><option value="hi">हिन्दी</option><option value="mixed">Hinglish</option>
      </select>
      <button type="button" className="choice-chip" disabled={phase!=="recording" && (busy || !!review || phase!=="idle")} onClick={record}>
        {phase==="recording"?<><Square size={14}/> Stop</>:<><Mic size={14}/>{phase==="idle"?"Speak":"Working…"}</>}</button>
      {reply && <button type="button" className="choice-chip" onClick={()=>{
        if (!window.speechSynthesis) return show("Speech playback unavailable.");
        const speech=new SpeechSynthesisUtterance(reply);
        speech.lang="en-IN"; window.speechSynthesis.cancel(); window.speechSynthesis.speak(speech);
      }}><Volume2 size={14}/> Listen</button>}
    </div>
    <small role="status">{status || "Up to 20 seconds · Audio goes to Gemini for transcription."}</small>
    {review && <div className="diner">
      <label>Check diet, allergens, budget and quantities. Edit any errors.
        <textarea aria-label="Review voice draft" rows={3} maxLength={2000} style={{width:"100%",font:"inherit",padding:8}}
          value={review} onChange={e=>edit(e.target.value)}/>
      </label>
      <div className="bonus-row">
        <button type="button" className="choice-chip" disabled={busy || !review.trim() || review.includes("[?]")}
          onClick={()=>{draft(review);edit("");show("");}}>Use reviewed text</button>
        <button type="button" className="choice-chip" onClick={()=>{edit("");show("");}}>Discard</button>
      </div>
    </div>}
  </div>;
}
