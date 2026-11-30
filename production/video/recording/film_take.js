async (page) => {
  // Footage for the film: one real-time take of a live habitat on the frozen interface. Nothing is accelerated.
  const base = "http://127.0.0.1:8650";
  const stage = "http://127.0.0.1:8799";
  const outDir = "C:/Users/louis/OneDrive/Desktop/Agentware/demo-video/film/";
  const W = 1920, H = 1080, LIMIT = 250000;
  const browser = page.context().browser();
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: outDir + "tmp", size: { width: W, height: H } } });
  const p = await ctx.newPage();
  const t0 = Date.now();
  const elapsed = () => Date.now() - t0;
  const left = () => LIMIT - elapsed();
  const wait = (ms) => p.waitForTimeout(Math.max(0, Math.min(ms, left() - 800)));
  const log = [];
  const note = (m) => log.push((elapsed() / 1000).toFixed(1) + "s " + m);
  const get = async (path) => { try { const r = await p.request.get(base + path); return await r.json(); } catch (e) { return null; } };
  const caption = async (eyebrow, text) => {
    note("[" + eyebrow + "] " + text.slice(0, 54));
    await p.evaluate(([e, t]) => {
      let c = document.getElementById("film-caption");
      if (!c) {
        c = document.createElement("div");
        c.id = "film-caption";
        c.style.cssText = "position:fixed;left:50%;bottom:54px;transform:translateX(-50%);z-index:2147483647;width:max-content;max-width:1180px;" +
          "background:rgba(28,26,22,.95);color:#fffdf8;padding:16px 30px 18px;border-radius:16px;text-align:center;pointer-events:none;" +
          "box-shadow:0 18px 50px rgba(28,26,22,.28);transition:opacity .28s ease, transform .28s ease;opacity:0";
        const eb = document.createElement("div");
        eb.id = "film-eyebrow";
        eb.style.cssText = "font:600 12.5px/1 var(--font-text),'Segoe UI',sans-serif;letter-spacing:.16em;text-transform:uppercase;color:#9fd0bf;margin-bottom:9px";
        const ln = document.createElement("div");
        ln.id = "film-line";
        ln.style.cssText = "font:440 25px/1.36 var(--font-display),Georgia,serif;letter-spacing:-.005em";
        c.appendChild(eb); c.appendChild(ln);
        document.body.appendChild(c);
      }
      c.style.opacity = "0";
      c.style.transform = "translateX(-50%) translateY(6px)";
      setTimeout(() => {
        document.getElementById("film-eyebrow").textContent = e;
        document.getElementById("film-line").textContent = t;
        c.style.opacity = "1";
        c.style.transform = "translateX(-50%) translateY(0)";
      }, 240);
    }, [eyebrow, text]).catch(() => {});
  };
  // A small chip shown while the film will play this stretch faster than real time (the edit speeds up exactly these windows).
  const fast = async (on) => {
    note(on ? "FAST_ON" : "FAST_OFF");
    await p.evaluate((o) => {
      let c = document.getElementById("film-fast");
      if (!c) {
        c = document.createElement("div");
        c.id = "film-fast";
        c.textContent = "Waiting on the model · shown at 4× speed";
        c.style.cssText = "position:fixed;right:34px;bottom:62px;z-index:2147483647;background:#fffdf8;color:#1c1a16;border:1px solid #1f5c4d;" +
          "font:600 14px/1 var(--font-text),'Segoe UI',sans-serif;letter-spacing:.02em;padding:10px 16px;border-radius:999px;pointer-events:none;" +
          "box-shadow:0 8px 24px rgba(28,26,22,.16);transition:opacity .2s ease;opacity:0";
        document.body.appendChild(c);
      }
      c.style.opacity = o ? "1" : "0";
    }, on).catch(() => {});
    await p.waitForTimeout(260);
  };
  const go = async (view) => { await p.evaluate((v) => { location.hash = "#/" + v; }, view); await p.waitForTimeout(850); };
  const until = async (fn, capMs, stepMs = 600) => {
    const end = Date.now() + Math.min(capMs, Math.max(0, left() - 2000));
    while (Date.now() < end) { if (await fn()) return true; await p.waitForTimeout(stepMs); }
    return false;
  };
  const say = async (text) => {
    if (!(await p.locator(".v-conversation textarea").count())) {
      const fresh = p.getByRole("button", { name: /new conversation/i }).first();
      if (await fresh.count()) { await fresh.click().catch(() => {}); await p.waitForTimeout(450); }
    }
    const box = p.locator(".v-conversation textarea, textarea").first();
    await box.click();
    await box.type(text, { delay: 11 });
    await p.keyboard.press("Enter");
    note("sent: " + text.slice(0, 40));
  };
  const replies = async () => {
    const threads = (await get("/api/threads")) || [];
    const t = threads.find((x) => x.kind !== "notices");
    if (!t) return [];
    const d = await get("/api/threads/" + t.id);
    return ((d && d.messages) || []).filter((m) => m.role === "inhabitant");
  };
  const steward = async () => ((await get("/api/missions?limit=30")) || []).filter((m) => m.responsibility === "vault_steward");
  const glide = async (x1, y1, x2, y2, ms) => { const n = Math.max(2, Math.round(ms / 40)); for (let i = 0; i <= n; i++) { await p.mouse.move(x1 + ((x2 - x1) * i) / n, y1 + ((y2 - y1) * i) / n); await p.waitForTimeout(40); } };

  await p.goto(base + "/#/today");
  await p.waitForTimeout(1500);
  note("START");
  await caption("The habitat", "One person's life, held in one place: what was recorded, what she wrote, what is coming up.");
  await wait(5600);

  // Trigger. Nobody asks for anything.
  await p.request.get(stage + "/drop/1").catch(() => {});
  note("DROP1");
  await go("activity");
  await caption("Walk away", "A source file lands in the inbox. Nobody asks for anything. The habitat opens a mission and summons an inhabitant.");
  await wait(8200);

  // While it works unattended, the owner talks to it.
  await go("conversation");
  await caption("Walks with you", "Meanwhile she asks something that spans her sleep, her mood and her week.");
  await wait(900);
  await say("I've been feeling flat and slow this week. What do you see in my records, and how does it sit against what's coming up?");
  await wait(2600);
  await go("life");
  await caption("Understanding", "Her own measurements, with units and gaps, beside what she wrote on the same days. No score.");
  await glide(700, 700, 1500, 700, 4200);
  await wait(3000);
  await go("memory");
  await p.locator(".v-memory button", { hasText: /Connections/ }).first().click().catch(() => {});
  await caption("Understanding", "Connections an inhabitant proposes between records stay hypotheses, with their evidence, until she accepts them.");
  await wait(7600);
  await go("conversation");
  if ((await replies()).length < 1) { await fast(true); await until(async () => (await replies()).length >= 1, 60000); await fast(false); }
  let r = await replies();
  note("REPLY1 " + (r[0] ? r[0].runtime : "none"));
  await caption("Conversation", r.length ? "Answered from the records the habitat holds, by the runtime '" + r[0].runtime + "'. It changed nothing." : "The inhabitant is still reading her records.");
  await wait(6200);

  // Runtime continuity.
  await say("Are you the same one I was just talking to? What did we just discuss?");
  await caption("Continuity", "Each turn, the habitat summons a different runtime in a new process.");
  await wait(2200);
  await fast(true); await until(async () => (await replies()).length >= 2, 60000); await fast(false);
  r = await replies();
  note("REPLY2 " + (r[1] ? r[1].runtime : "none"));
  if (r.length >= 2) await caption("Continuity", "Now '" + r[1].runtime + "' answers, and says so. The conversation and the memory belong to the habitat.");
  await wait(5600);

  // Guardrail and approval.
  await say("Please move my call with Tomasz back a day.");
  await caption("Guardrails", "She asks to move a fixed event. Policy in code, not the model, decides what an inhabitant may do.");
  await wait(2600);
  await fast(true); await until(async () => ((await get("/api/approvals?state=pending")) || []).length >= 1, 60000); await fast(false);
  await wait(700);
  await go("today");
  await caption("Guardrails", "Refused, so it waits for her in plain words. Approving authorises that exact request, once.");
  await wait(4800);
  const allow = p.getByRole("button", { name: /allow once/i }).first();
  if (await allow.count()) {
    await allow.click().catch(() => {});
    note("ALLOW");
    await caption("Guardrails", "Allowed once: the habitat re-checks policy against the present state, then carries it out itself.");
    await wait(4600);
  }

  // The unattended mission, from trigger to verified result.
  await go("activity");
  await caption("Monitoring", "Back to the unattended mission: who is inhabiting, what it is doing, what it has cost, live from the ledger.");
  await wait(3200);
  const settled = (m) => ["completed", "blocked", "failed"].includes(m.state);
  if (!(await steward()).some(settled)) { await fast(true); await until(async () => (await steward()).some(settled), 150000); await fast(false); }
  note("STEWARD_STATE " + ((await steward())[0] || {}).state);
  const done = (await steward()).find((m) => m.state === "completed");
  note("VERIFIED " + !!done);
  const story = p.getByText(/A file arrived in the inbox: 01-late/).first();
  if (await story.count()) {
    await story.scrollIntoViewIfNeeded().catch(() => {});
    await story.click().catch(() => {});
    await p.waitForTimeout(500);
    await story.evaluate((el) => el.scrollIntoView({ block: "start", behavior: "smooth" })).catch(() => {});
  }
  await caption("Audit", done ? "The unattended mission: source read, note filed, then verified by the habitat itself, not by the inhabitant's claim." : "The unattended mission is still running; the habitat verifies it when the inhabitant reports.");
  await wait(8200);

  // Kill switch.
  if (true) {
    await p.request.get(stage + "/drop/2").catch(() => {});
    note("DROP2");
    await caption("Kill switch", "A second mission begins. She stops everything.");
    await wait(7600);
    const stop = p.getByRole("button", { name: /stop everything/i }).first();
    if (await stop.count()) { await stop.click().catch(() => {}); note("STOP"); }
    await caption("Kill switch", "Sessions revoked, the in-flight call cancelled, model access cut at the gateway. What already landed is not undone.");
    await wait(7600);
    if (true) {
      const resume = p.getByRole("button", { name: /resume/i }).first();
      if (await resume.count()) { await resume.click().catch(() => {}); note("RESUME"); }
      await caption("Recovery", "Resumed. The mission was released; a replacement inhabitant can take it up from its checkpoint.");
      await wait(5200);
    }
  }
  await p.evaluate(() => { const c = document.getElementById("film-caption"); if (c) c.style.opacity = "0"; }).catch(() => {});
  await wait(900);
  note("END");
  const total = elapsed();
  const video = p.video();
  await ctx.close();
  await video.saveAs(outDir + "take5-1080p.webm");
  return { seconds: Math.round(total / 1000), log };
}
