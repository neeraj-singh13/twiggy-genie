// Standalone Edge test. Playwright uses a synthetic file, never the physical microphone.
const {chromium} = require("playwright-core");
const {randomUUID} = require("node:crypto");
const assert = require("node:assert/strict");
const path = require("node:path");
const {execFileSync} = require("node:child_process");

function verifyVoice(text, ids) {
  const root = path.resolve(__dirname, "..");
  const python = process.platform === "win32" ? path.join(root, ".venv/Scripts/python.exe") : "python3";
  execFileSync(python, ["-c", [
    "import json, sys",
    "from evals.bonus_live import verify_voice, verify_dishes",
    "draft, ids = json.load(sys.stdin)",
    "verify_voice(draft, 300)",
    "if ids is not None: verify_dishes(ids, 300)"
  ].join("\n")], {cwd:root, input:JSON.stringify([text, ids]), env:{...process.env, PYTHONUTF8:"1"}});
}
module.exports = {verifyVoice};

if (require.main === module) (async () => {
  const voiceOnly = process.argv.includes("--voice-only");
  const file = path.resolve(process.argv[2]);
  const b = await chromium.launch({channel:"msedge",headless:true,args:[
    "--use-fake-ui-for-media-stream","--use-fake-device-for-media-stream",
    "--use-file-for-fake-audio-capture="+file+"%noloop"
  ]});
  try {
    const p = await b.newPage();
    p.setDefaultTimeout(45000);
    await p.goto("http://127.0.0.1:13000");
    const button = name => p.getByRole("button",{name,exact:true});
    await p.getByRole("tab",{name:"Create account"}).click();
    await p.getByLabel("Email address").fill(randomUUID()+"@example.com");
    await p.getByLabel("Password").fill(randomUUID());
    await button("Create account").click();
    if (!voiceOnly) {
    await p.locator(".group-box summary").click();
    await button("Exclude peanut for diner 1").click();
    await button("Exclude tree_nut for diner 2").click();
    await button("Build & preview").click();
    await button("Say yes").waitFor();
    await p.locator(".safety").getByText(/Cart revalidated/).waitFor();
    assert.equal(await p.locator(".cart-item").count(),3);
    assert.match(await p.locator(".cart-summary").innerText(),/552/);
    await button("Say yes").click();
    await p.locator(".safety").getByText(/Confirmation consumed/).waitFor();
    await p.locator(".cart-empty").waitFor();
    console.log("PASS group builder, safety events, confirmation, cart cleared");
    }
    await p.getByLabel("Voice language").selectOption("mixed");
    await button("Speak").click();
    await button("Stop").waitFor();
    await p.waitForTimeout(8500);
    const captured = p.waitForResponse(r=>r.url().includes("/genie/transcribe?"));
    await button("Stop").click();
    const response = await captured;
    if(!response.ok()) throw new Error("Transcription rejected: "+(await response.json()).detail);
    const review=p.getByLabel("Review voice draft");
    const text=await review.inputValue();
    console.log("Captured draft",text);
    assert.match(text,/vegetarian/i);
    assert.match(text,/peanut/i);
    assert.match(text,/300|three hundred/i);
    if (voiceOnly) verifyVoice(text, null);
    assert.equal(await p.getByLabel("Message Genie").inputValue(),"");
    await button("Use reviewed text").click();
    assert.equal(await p.getByLabel("Message Genie").inputValue(),text);
    await button("Send message").click();
    await p.locator(".safety").getByText(/filters applied/).waitFor();
    if (voiceOnly) {
      await p.locator(".message.genie .bubble p").filter({hasText:"₹"}).last().waitFor();
      await p.locator(".composer input:enabled").waitFor();
      const reply = await p.locator(".message.genie .bubble p").last().innerText();
      const ids = reply.match(/\bD\d{4}\b/g) || [];
      verifyVoice(text, ids);
      const orders = await p.request.get("http://127.0.0.1:13000/api/gateway/api/orders");
      assert.equal(orders.status(),200);
      assert.deepEqual(await orders.json(),[]);
      console.log("PASS vegetarian, peanut excluded, INR 300 cap, zero orders", ids);
    }
    assert.equal(await p.locator(".cart-item").count(),0);
    console.log("PASS simulated microphone, review, send, filtered results");
    await p.setViewportSize({width:390,height:844});
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth));
    console.log("PASS mobile width");
  } finally {await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
