const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const path = require("node:path");

(async () => {
  const browser = await chromium.launch({channel:"msedge", headless:true});
  try {
    for (const width of [1440, 768, 390, 320]) {
      const page = await browser.newPage({viewport:{width,height:860}, reducedMotion:"reduce", deviceScaleFactor:0.65});
      page.setDefaultTimeout(5000);
      const errors = [];
      page.on("pageerror", e => errors.push(e.message));
      const check = async name => {
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name+" overflow at "+width);
        if (process.env.UI_SCREENSHOTS) await page.screenshot({path:path.join(process.env.UI_SCREENSHOTS,name+width+".png"),fullPage:true});
      };
      const url = process.env.UI_URL || "http://127.0.0.1:13000";
      await page.goto(url);
      await page.getByRole("tab",{name:"Sign in"}).waitFor();
      await check("login");
      if (width > 740) {
        await page.getByLabel("Next feature").click();
        await page.getByText("many tastes.").waitFor();
        await page.getByLabel("Previous feature").click();
      }
      await page.getByLabel("Show characters").click();
      assert.equal(await page.getByLabel("Password").getAttribute("type"),"text");
      await page.getByRole("tab",{name:"Create account"}).click();
      assert.equal(await page.getByLabel("Password").getAttribute("type"),"password");
      await page.getByLabel("City").selectOption("Delhi");
      await check("signup");
      // Render a signed-in session without creating users or placing orders.
      await page.route("**/api/gateway/api/profile", route => route.fulfill({json:{user_id:"demo",city:"Delhi",diet:"veg",budget:500,allergens:["egg"],location_source:"city_center"}}));
      await page.route("**/api/gateway/api/cart", route => route.fulfill({json:{items:[],total:0,restaurant_id:null,eta_minutes:null}}));
      await page.reload();
      await page.getByLabel("Message Genie").waitFor();
      assert.equal(await page.getByText("Estimated delivery").count(),0);
      await check("chat");
      await page.route("**/api/gateway/api/genie/chat/stream", route => {
        const events = [
          ["tool", {name:"view_cart", status:"done", arguments:{}}],
          ["tool", {name:"search_dishes", status:"done", arguments:{limit:5}}],
          ["delta", {text:"Chilli Paneer · ₹409 · 27 min"}],
          ["done", {awaiting_confirmation:false}]
        ];
        return route.fulfill({contentType:"text/event-stream", body:events.map(([event,data]) =>
          "event: "+event+"\ndata: "+JSON.stringify(data)+"\n\n").join("")});
      });
      await page.getByLabel("Message Genie").fill("Find spicy food");
      await page.getByLabel("Send message").click();
      await page.getByText("Chilli Paneer",{exact:false}).waitFor();
      const activity = page.locator(".activity > summary");
      const tool = page.getByText("search_dishes",{exact:true});
      assert.equal(await page.getByText("view_cart").isVisible(),false);
      assert.equal(await tool.isVisible(),false);
      assert.equal(await page.locator(".bubble p + .activity").count(),1);
      await check("reply");
      await activity.click();
      await tool.click();
      const args = page.locator(".tool-row pre").filter({hasText:"limit"});
      await args.waitFor();
      await activity.click();
      assert.equal(await args.isVisible(),false);
      await page.locator(".group-box summary").click();
      await check("group");
      await page.getByRole("button",{name:"Profile",exact:true}).click();
      await page.getByText("Personal preferences").waitFor();
      await check("profile");
      assert.deepEqual(errors,[]);
      console.log(width+"px passed");
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e=>{ console.error(e); process.exitCode=1; });
