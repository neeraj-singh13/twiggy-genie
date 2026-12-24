"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight, Check, ChevronRight, Clock3, Eye, EyeOff, Flame, Mail, ArrowLeft, LockKeyhole, LogOut,
  MapPin, Minus, Plus, Send, ShieldCheck, ShoppingBag, Sparkles, Sprout,
  Trash2, UserRound, UtensilsCrossed, WandSparkles, Wrench,
} from "lucide-react";
import { readEvents, StreamEvent } from "@/lib/stream";
import { Diner, GroupForm, Notice, Safety, Voice } from "./bonus";

type Profile = {
  user_id: string; address: string | null; city: string; diet: string; allergens: string[];
  budget: number | null; lat: number; lng: number; location_source: "city_center" | "custom";
};
type CartItem = { dish_id: string; name: string; unit_price: number; quantity: number };
type Cart = { restaurant_id: string | null; items: CartItem[]; total: number; eta_minutes: number | null;
  group?: {budget:number; diners:Diner[]; ids:string[]} | null };
type Tool = { name: string; status: string; arguments: Record<string, unknown> };
type Message = { id: string; role: "user" | "genie"; text: string; tools: Tool[] };

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];
const EMPTY: Cart = { restaurant_id: null, items: [], total: 0, eta_minutes: null };
const money = (n: number) => "₹" + n.toLocaleString("en-IN");
const id = () => crypto.randomUUID();

async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch("/api/gateway" + path, {
    ...options, cache: "no-store",
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "Please check your details and try again.");
  }
  return response.json() as Promise<T>;
}

function BrandMark({ small = false }: { small?: boolean }) {
  return <span className={small ? "brand-mark small" : "brand-mark"} aria-hidden="true">
    <svg viewBox="0 0 40 40" fill="none">
      <path d="M8 23h24c-1 6-5.8 10-12 10S9 29 8 23Z" stroke="currentColor" strokeWidth="2.3" strokeLinejoin="round"/>
      <path d="M12 35h16M20 22c0-7 1-12 9-15 1 7-2 12-9 15ZM19 19c-2-5-6-7-11-7 0 5 4 9 11 10" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  </span>;
}

function GenieIcon() {
  return <span className="genie-icon" aria-hidden="true"><Sparkles size={19} strokeWidth={1.8}/></span>;
}

function Header({ profile, view, setView, logout }: {
  profile: Profile | null; view: "workspace" | "profile"; setView: (v: "workspace" | "profile") => void; logout: () => void;
}) {
  return <header className="topbar"><div className="topbar-inner">
    <button className="brand" onClick={() => setView("workspace")} aria-label="Twiggy Genie home">
      <BrandMark/><span>Twiggy <em>Genie</em></span>
    </button>
    {profile ? <>
      <nav className="main-nav" aria-label="Main navigation">
        <button className={view === "workspace" ? "active" : ""} onClick={() => setView("workspace")}><WandSparkles size={17}/> Workspace</button>
        <button className={view === "profile" ? "active" : ""} onClick={() => setView("profile")}><UserRound size={17}/> Profile</button>
      </nav>
      <div className="account"><span className="account-avatar"><UserRound size={17}/></span>
        <span className="account-city"><MapPin size={14}/> {profile.city}</span>
        <button className="icon-button" onClick={logout} title="Sign out" aria-label="Sign out"><LogOut size={18}/></button>
      </div>
    </> : <div className="header-tag"><Sparkles size={15}/> AI dining concierge</div>}
  </div></header>;
}

const stories = [
  ["Good food,", "your way.", "Tell Genie what you’re craving. Find dishes that fit your taste, diet and budget."],
  ["One table,", "many tastes.", "Plan a meal for up to six people, with a shared budget and individual food preferences."],
  ["Just say", "the word.", "Speak in English, Hindi or Hinglish. Review your request before sending it to Genie."],
];

function Story() {
  const [index, setIndex] = useState(0);
  const [title, accent, description] = stories[index];
  return <section className="story-hero" aria-label="Explore Twiggy Genie">
    <div className="brand"><BrandMark/><span>Twiggy <em>Genie</em></span></div>
    <div className="story-copy" aria-live="polite">
      <div className="eyebrow light"><Sparkles size={16}/> AI DINING CONCIERGE</div>
      <h1 key={index}>{title}<br/><i>{accent}</i></h1>
      <p>{description}</p>
    </div>
    <div className="story-controls">
      <div className="story-steps">{stories.map(([name], i) =>
        <button key={name} aria-label={`Show feature ${i + 1}`} aria-pressed={index === i} onClick={() => setIndex(i)}/>)}</div>
      <button aria-label="Previous feature" onClick={() => setIndex((index + stories.length - 1) % stories.length)}><ArrowLeft size={19}/></button>
      <button aria-label="Next feature" onClick={() => setIndex((index + 1) % stories.length)}><ArrowRight size={19}/></button>
    </div>
  </section>;
}

function Auth({ onAuth }: { onAuth: () => Promise<void> }) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [visible, setVisible] = useState(false);
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    try {
      await api("/api/auth/" + mode, { method: "POST", body: JSON.stringify({ email, password, ...(mode === "signup" ? { city } : {}) }) });
      await onAuth();
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }
  function changeMode(next: "login" | "signup") { setMode(next); setVisible(false); setError(""); }
  return <main className="auth-shell">
    <Story/>
    <section className="auth-card">
      <svg className="cloche" aria-hidden="true" viewBox="0 0 88 64" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="47" cy="35" r="28" fill="#e1f2b8" stroke="none"/>
        <path d="M11 46h66l-6 6H17zM17 46a27 25 0 0 1 54 0M26 38q2-6 9-9M44 21v-5m-4 0h8"/>
        <path d="m68 4 2.5 8L78 15l-7.5 2.5L68 25l-2.5-7.5L58 15l7.5-3zM14 18v10m-5-5h10" fill="#fff"/>
      </svg>
      <h2>{mode === "login" ? "Welcome back" : "Create your account"}</h2>
      <p className="muted">{mode === "login" ? "Sign in to plan your next meal with Genie." : "Choose your city to discover dishes nearby."}</p>
      <div className="auth-tabs" role="tablist" aria-label="Account access">
        <button role="tab" aria-selected={mode === "login"} className={mode === "login" ? "selected" : ""} onClick={() => changeMode("login")}>Sign in</button>
        <button role="tab" aria-selected={mode === "signup"} className={mode === "signup" ? "selected" : ""} onClick={() => changeMode("signup")}>Create account</button>
      </div>
      <form className="form-stack" onSubmit={submit}>
        <label>Email address<span className="field-icon"><Mail size={18}/><input type="email" autoComplete="email" placeholder="you@example.com" required value={email} onChange={e => setEmail(e.target.value)}/></span></label>
        <div className="password-field"><label>Password<span className="field-icon"><LockKeyhole size={18}/><input type={visible ? "text" : "password"} autoComplete={mode === "login" ? "current-password" : "new-password"} placeholder={mode === "login" ? "Enter your password" : "At least 8 characters"} minLength={mode === "signup" ? 8 : 1} maxLength={128} required value={password} onChange={e => setPassword(e.target.value)}/></span></label>
          <button type="button" aria-label={visible ? "Hide characters" : "Show characters"} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={18}/> : <Eye size={18}/>}</button>
        </div>
        {mode === "signup" && <label>City<select value={city} onChange={e => setCity(e.target.value)}>{CITIES.map(c => <option key={c}>{c}</option>)}</select></label>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary wide" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"} <ArrowRight size={18}/></button>
      </form>
      <div className="privacy-note"><ShieldCheck size={16}/> You review every order before it’s placed.</div>
    </section>
  </main>;
}

function ProfileEditor({ profile, onSave, back }: { profile: Profile; onSave: (p: Profile) => void; back: () => void }) {
  const [draft, setDraft] = useState(profile);
  const [custom, setCustom] = useState(profile.location_source === "custom");
  const [budget, setBudget] = useState(profile.budget?.toString() || "");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  function toggleAllergen(a: string) {
    setDraft(p => ({ ...p, allergens: p.allergens.includes(a) ? p.allergens.filter(x => x !== a) : [...p.allergens, a] }));
  }
  async function save(e: FormEvent) {
    e.preventDefault(); setBusy(true); setNotice("");
    try {
      const result = await api<Profile>("/api/profile", { method: "PATCH", body: JSON.stringify({
        address: draft.address || null, city: draft.city, diet: draft.diet, allergens: draft.allergens,
        budget: budget ? Number(budget) : null, lat: custom ? draft.lat : null, lng: custom ? draft.lng : null,
      }) });
      setDraft(result); onSave(result); setNotice("Profile saved.");
    } catch (err) { setNotice((err as Error).message); }
    finally { setBusy(false); }
  }
  return <main className="page-shell profile-page">
    <button className="text-link" onClick={back}>← Back to workspace</button>
    <div className="page-heading"><div><div className="section-kicker"><span className="kicker-dot"/> ACCOUNT SETTINGS</div><h1>Dining profile</h1><p>Set the preferences Genie uses when finding your meals.</p></div></div>
    <form className="profile-card" onSubmit={save}>
      <div className="card-title"><span className="feature-icon"><UserRound size={19}/></span><div><h2>Personal preferences</h2><p className="muted">These settings apply to search and checkout.</p></div></div>
      <div className="form-grid">
        <label>City<select value={draft.city} onChange={e => { setDraft({ ...draft, city: e.target.value }); setCustom(false); }}>{CITIES.map(c => <option key={c}>{c}</option>)}</select></label>
        <label>Diet<select value={draft.diet} onChange={e => setDraft({ ...draft, diet: e.target.value })}>
          {[["unspecified", "No preference"], ["veg", "Vegetarian"], ["eggetarian", "Eggetarian"], ["nonveg", "Non-vegetarian"], ["jain", "Jain"]].map(([v, label]) => <option key={v} value={v}>{label}</option>)}
        </select></label>
        <label className="full">Delivery address<input value={draft.address || ""} maxLength={500} placeholder="Street, building and area" onChange={e => setDraft({ ...draft, address: e.target.value })}/></label>
        <label>Budget per order (₹)<input type="number" min="1" max="1000000" value={budget} placeholder="No limit" onChange={e => setBudget(e.target.value)}/></label>
        <div className="field-block"><span>Delivery location</span><label className="checkbox-label"><input type="checkbox" checked={custom} onChange={e => setCustom(e.target.checked)}/> Use custom coordinates</label></div>
        {custom && <>
          <label>Latitude<input type="number" step="any" min="-90" max="90" required value={draft.lat} onChange={e => setDraft({ ...draft, lat: Number(e.target.value) })}/></label>
          <label>Longitude<input type="number" step="any" min="-180" max="180" required value={draft.lng} onChange={e => setDraft({ ...draft, lng: Number(e.target.value) })}/></label>
        </>}
      </div>
      <div className="allergen-field"><span>Allergens to avoid</span><div className="chip-wrap">
        {ALLERGENS.map(a => <button type="button" key={a} className={"choice-chip " + (draft.allergens.includes(a) ? "chosen" : "")} onClick={() => toggleAllergen(a)} aria-pressed={draft.allergens.includes(a)}>{draft.allergens.includes(a) && <Check size={14}/>} {a.replace("_", " ")}</button>)}
      </div></div>
      <div className="form-actions"><button className="primary" disabled={busy}>{busy ? "Saving…" : "Save profile"} <ArrowRight size={17}/></button>{notice && <span role="status">{notice}</span>}</div>
    </form>
  </main>;
}

function ToolActivity({ tools }: { tools: Tool[] }) {
  if (!tools.length) return null;
  return <details className="activity">
    <summary>Genie’s activity <ChevronRight size={13}/></summary>
    <div className="tool-list">{tools.map((tool, i) => <details className="tool-row" key={i}>
    <summary><Wrench size={14}/><span>{tool.name}</span><span className={"tool-status " + tool.status}>{tool.status}</span><ChevronRight size={14}/></summary>
    <pre>{JSON.stringify(tool.arguments, null, 2)}</pre>
    </details>)}</div>
  </details>;
}

function CartPanel({ cart, busy, change, preview, clear }: {
  clear: () => void;
  cart: Cart; busy: boolean; change: (item: CartItem, quantity: number) => void; preview: () => void;
}) {
  return <aside className="cart-panel">
    <div className="panel-heading"><div className="panel-heading-title"><span className="feature-icon"><ShoppingBag size={19}/></span><h2>Live cart</h2></div>
      <span className="live-pill"><i/> Live</span></div>
    {cart.items.length === 0 ? <div className="cart-empty">
      <div className="empty-bag"><ShoppingBag size={34} strokeWidth={1.4}/><Sparkles size={14} className="bag-sparkle"/></div>
      <h3>Your cart is empty</h3><p>Ask Genie to find a dish and add it to your cart.</p>
    </div> : <div className="cart-items">{cart.items.map(item => <div className="cart-item" key={item.dish_id}>
      <div className="cart-item-head"><strong>{cart.group && "Diner " + (cart.group.ids.indexOf(item.dish_id)+1) + " · "}{item.name}</strong>{!cart.group && <button className="mini-icon" disabled={busy} onClick={() => change(item, 0)} aria-label={"Remove " + item.name}><Trash2 size={15}/></button>}</div>
      <div className="cart-item-bottom"><span>{money(item.unit_price * item.quantity)}</span>
        {!cart.group && <div className="stepper"><button disabled={busy || item.quantity <= 1} onClick={() => change(item, item.quantity - 1)} aria-label="Decrease quantity"><Minus size={13}/></button>
          <span>{item.quantity}</span><button disabled={busy || item.quantity >= 20} onClick={() => change(item, item.quantity + 1)} aria-label="Increase quantity"><Plus size={13}/></button></div>}</div>
    </div>)}</div>}
    <div className="cart-summary">
      {cart.group && <div><span>Group cap {money(cart.group.budget)}</span><button className="choice-chip" disabled={busy} onClick={clear}>Clear group</button></div>}
      <div><span>Items</span><strong>{cart.items.reduce((n, i) => n + i.quantity, 0)}</strong></div>
      {cart.eta_minutes !== null && <div><span><Clock3 size={14}/> Estimated delivery</span><strong>{cart.eta_minutes} min</strong></div>}
      <div className="total"><span>Estimated total</span><strong>{money(cart.total)}</strong></div>
      <button className="primary wide" disabled={!cart.items.length || busy} onClick={preview}>Preview order <ArrowRight size={17}/></button>
      <p className="cart-foot"><ShieldCheck size={14}/> You confirm before ordering</p>
    </div>
  </aside>;
}

function Workspace({ profile, cart, setCart, refreshCart }: {
  profile: Profile; cart: Cart; setCart: (c: Cart) => void; refreshCart: () => Promise<void>;
}) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [thread, setThread] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cartBusy, setCartBusy] = useState(false);
  const [awaiting, setAwaiting] = useState(false);
  const [notices, log] = useState<Notice[]>([]);
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (messages.length) end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [messages]);
  useEffect(() => {
    const timer = setInterval(() => { if (!busy && !cartBusy) void refreshCart(); }, 10000);
    return () => clearInterval(timer);
  }, [busy, cartBusy, refreshCart]);
  async function send(text: string, label?: string) {
    text = text.trim();
    if (!text || busy || cartBusy) return;
    const replyId = id();
    setMessages(m => [...m, { id: id(), role: "user", text: label || text, tools: [] }, { id: replyId, role: "genie", text: "", tools: [] }]);
    setInput(""); setBusy(true); setError(""); setAwaiting(false);
    function handle({ event, data }: StreamEvent) {
      if (event === "thread") setThread(String(data.thread_id));
      if (event === "safety") log(prev => [...prev.slice(-4), data as unknown as Notice]);
      if (event === "cart") setCart(data as unknown as Cart);
      if (event === "done") setAwaiting(Boolean(data.awaiting_confirmation));
      if (event === "error") setError(String(data.message));
      if (event === "delta") setMessages(m => m.map(x => x.id === replyId ? { ...x, text: x.text + String(data.text) } : x));
      if (event === "tool") setMessages(m => m.map(x => {
        if (x.id !== replyId) return x;
        const tool = data as unknown as Tool;
        const tools = [...x.tools];
        const last = tools.findLastIndex(t => t.name === tool.name && t.status === "running");
        if (tool.status !== "running" && last >= 0) tools[last] = tool;
        else tools.push(tool);
        return { ...x, tools };
      }));
    }
    try {
      const response = await fetch("/api/gateway/api/genie/chat/stream", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: text, thread_id: thread }),
      });
      if (!response.ok) throw new Error("Unable to start the conversation.");
      await readEvents(response, handle);
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); await refreshCart(); }
  }
  async function changeCart(item: CartItem | null, quantity: number) {
    setCartBusy(true); setAwaiting(false); setError("");
    try {
      const result = await api<Cart>(item ? "/api/cart/items/" + encodeURIComponent(item.dish_id) : "/api/cart", {
        method: quantity ? "PUT" : "DELETE", ...(quantity ? { body: JSON.stringify({ quantity }) } : {}),
      });
      setCart(result);
      log([{level:"info", text:"Cart changed. Request a fresh preview."}]);
    } catch (err) { setError((err as Error).message); }
    finally { setCartBusy(false); }
  }
  return <main className="page-shell">
    <div className="workspace-grid"><div className="workspace-main">
      <section className="workspace-hero"><div className="hero-copy">
        <div className="eyebrow light"><Sparkles size={14}/> DINING IN {profile.city.toUpperCase()}</div>
        <h1>What are you <i>craving?</i></h1>
      </div></section>
      <GroupForm send={send} busy={busy || cartBusy || !!cart.items.length} allergens={ALLERGENS}/>
      <section className="conversation">
        <div className="conversation-header"><div className="panel-heading-title"><GenieIcon/><h2>Ask Genie</h2></div><span className="live-pill"><i/> {busy ? "Working…" : "Ready"}</span></div>
        <div className="messages" aria-live="polite">
          <div className="message genie"><GenieIcon/><div className="bubble"><p>Hi, I’m Genie. I can help you find a meal, refine your cart, and preview an order.</p></div></div>
          {!messages.length && <div className="suggestions">
            {[
              {icon: Flame, title: "Spicy under ₹400", prompt: "Find spicy dishes under 400"},
              {icon: UtensilsCrossed, title: "Dosa nearby", prompt: "Find dosa in my city"},
              {icon: ShoppingBag, title: "Show my cart", prompt: "Show my cart"},
            ].map(({icon: Icon, title, prompt}) =>
              <button key={title} onClick={() => void send(prompt)}><Icon size={16}/>{title}<ChevronRight size={14}/></button>)}
          </div>}
          {messages.map(m => <div className={"message " + m.role} key={m.id}>
            {m.role === "genie" && <GenieIcon/>}<div className="bubble">
              {m.text && <p>{m.text}</p>}
              {!m.text && busy && m.role === "genie" && <span className="thinking">Genie is working<span>…</span></span>}
              {m.tools.length > 0 && <ToolActivity tools={m.tools}/>}
            </div>
          </div>)}
          <div ref={end}/>
        </div>
        {awaiting && <div className="confirm-bar"><span><ShieldCheck size={16}/> Waiting for your confirmation</span><button onClick={() => void send("yes")} disabled={busy}>Say yes <Check size={15}/></button></div>}
        {error && <p className="error inline-error" role="alert">{error}</p>}
        <Voice draft={setInput} busy={busy || cartBusy || !!input} reply={messages.findLast(m=>m.role==="genie")?.text || ""}/>
        <form className="composer" onSubmit={e => { e.preventDefault(); void send(input); }}>
          <input aria-label="Message Genie" placeholder="Ask Genie about a meal…" value={input} maxLength={2000} disabled={busy} onChange={e => setInput(e.target.value)}/>
          <button className="send-button" disabled={busy || !input.trim()} aria-label="Send message"><Send size={18}/></button>
        </form>
      </section>
    </div><div className="side-stack">
      <Safety notices={notices} diet={profile.diet} allergens={profile.allergens} budget={profile.budget} total={cart.total}/>
      <CartPanel cart={cart} busy={cartBusy || busy} change={(item, qty) => void changeCart(item, qty)}
        clear={()=>void changeCart(null,0)} preview={() => void send("preview order")}/>
    </div></div>
  </main>;
}

export default function Home() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [view, setView] = useState<"workspace" | "profile">("workspace");
  const [cart, setCart] = useState<Cart>(EMPTY);
  const [ready, setReady] = useState(false);
  const refreshCart = useCallback(async () => {
    try { setCart(await api<Cart>("/api/cart")); } catch { /* Retain the last known cart. */ }
  }, []);
  useEffect(() => {
    let active = true;
    api<Profile>("/api/profile").then(p => { if (active) { setProfile(p); void refreshCart(); } }).catch(() => {}).finally(() => { if (active) setReady(true); });
    return () => { active = false; };
  }, [refreshCart]);
  async function onAuth() {
    const p = await api<Profile>("/api/profile");
    setProfile(p); setView("workspace"); await refreshCart();
  }
  async function logout() {
    await api("/session/logout", { method: "POST" });
    setProfile(null); setCart(EMPTY); setView("workspace");
  }
  return <>{profile && <Header profile={profile} view={view} setView={setView} logout={() => void logout()}/>}
    {!ready ? <div className="loading-shell"><BrandMark/><span>Loading workspace…</span></div> :
      !profile ? <Auth onAuth={onAuth}/> :
      view === "profile" ? <ProfileEditor key={profile.user_id} profile={profile} onSave={setProfile} back={() => setView("workspace")}/> :
      <Workspace profile={profile} cart={cart} setCart={setCart} refreshCart={refreshCart}/>}
    {profile && <footer className="site-footer"><span><Sprout size={15}/> Twiggy Genie</span><span>Dining concierge workspace</span></footer>}
  </>;
}
