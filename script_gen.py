"""Asks Groq (free tier) to write the script: 4 scenes, one fact each."""
import json, os, random, time, urllib.error, urllib.request
import render
import scenes as scene_engine
BASE = "https://api.groq.com/openai/v1"
PREFERRED = ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"]
TYPES = {"planets", "sizes", "zoom", "rocket"}
ANGLES = [
    "extreme scale (huge or tiny)", "time: how long things take or last",
    "speed and motion", "temperature extremes",
    "things that sound fake but are true", "what would happen if you were really there",
    "records and extremes of the solar system", "space compared with everyday life",
]

PROMPT = """You are a viral short-form video scriptwriter AND editor (TikTok, Reels, Shorts) in the space niche.
Write ONE 24-second "Space Facts" video: 4 scenes of about 6 seconds. Every caption is also READ ALOUD by a
narrator, so write for the ear.

STORY STRUCTURE (retention editing):
1. HOOK (scene 1, seconds 0-3): MAX 8 words. Curiosity gap: a shocking exact number or a contradiction that
   makes the viewer need the answer, but do NOT give the answer. Use odd specific numbers (1,300 or 88),
   not round ones. Never a greeting, never "Did you know". Must work as on-screen text with the sound off.
2. BUILD (scene 2): promise is clear, then deepen it with a comparison the viewer can picture
   (a city, a car, a stadium, a lifetime).
3. TWIST (scene 3): pattern interrupt. Break what the viewer expects, the most mind-blowing fact.
4. PAYOFF + LOOP (scene 4): answer the hook in one punchy line, then loop back to it or ask a question
   that makes people comment.

WRITING RULES:
- Each caption: max 10 words (hook max 8). One idea, one number. Short everyday words, active verbs.
- The 4 captions are ONE connected story. Each one makes the viewer need the next.
- Make the viewer feel something: awe, fear or disbelief. Cut every filler word. Numbers must be easy to say aloud.
- Strictly true. One fact per caption, verified by NASA or ESA. Say "about" for rounded numbers. Never guess or invent.
- Today's angle: {angle}. Choose a topic that fits it.

SCENES: every scene has a "spec" that draws it on a 135x240 canvas (keep y between 40 and 178).
Make each scene look different and match its caption.
DRAWING RULES: draw every real object with a "body" element (pre-drawn, always looks right):
{"type":"body","name":N,"x":..,"y":..,"r":..,optional "grow_to","grow_time","orbit","move_to","at","until","shake"}
N = sun|mercury|venus|earth|moon|mars|jupiter|saturn|uranus|neptune|asteroid|blackhole|rocket
r = radius: planets 3-60, keep true relative sizes (Jupiter about 11x Earth). Rocket r = half its height, 10-30.
Use "disc"/"rect"/"explosion" only for extras (stars, flames, supernova).
spec = {"background": "space|sky|dark|ocean", "label": "MAX 3 WORDS CAPS", "elements": [1 to 12 items]}
Element types (times in seconds, 0 to 6):
- body: see above
- disc: {"type":"disc","x":0-135,"y":40-178,"r":1-60,"color":C, optional "grow_to":r,"grow_time":s,"orbit":{"cx":..,"cy":..,"radius":..,"period":..,"phase":..},"move_to":[x,y],"move_time":s,"at":s,"until":s,"shake":0-3}
- rect: {"type":"rect","x":..,"y":..,"w":..,"h":..,"color":C, optional move_to/at/until/shake}
- explosion: {"type":"explosion","x":..,"y":..,"r":..,"at":s}
C = white|yellow|orange|red|blue|green|brown|gray|black|sand|cyan|purple|pink
Also give each scene a fallback "scene": planets|sizes|zoom|rocket (repeats allowed).
EDITING RULES: never leave a scene static more than 3 seconds. Every scene needs at least 2 visual beats:
motion from t=0 (orbit, shake, grow_to or move_to), then a NEW element or change at "at": 3 (an explosion,
a new body appearing, a move_to). Scene 1 must move immediately. Use "label" for the key number (max 3 words).
OUTPUT: valid JSON only (no comments, no trailing commas), in this order:
{"hook_candidates": [5 different hooks, max 9 words each],
 "topic": "...",
 "hashtags": ["#space", ...max 5],
 "scenes": [4 objects: {"scene": "planets|sizes|zoom|rocket", "caption": "...", "label": "MAX 3 WORDS CAPS", "spec": {...}}]}
Scene 1's caption must be the best of your 5 hook candidates.
Do not repeat these recent facts: {recent}"""


def _call(path, body=None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"],
                 "Content-Type": "application/json", "User-Agent": "space-shorts-bot/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Groq {path} HTTP {e.code}: {e.read().decode()[:300]}")


_model = None


def pick_model():
    global _model
    if _model is None:
        ids = {m["id"] for m in _call("/models")["data"]}
        print("Groq models available:", sorted(ids))
        _model = next((m for m in PREFERRED if m in ids), None)
        if _model is None:
            raise RuntimeError("none of the preferred models is available")
        print("Using model:", _model)
    return _model


def ask_groq(recent):
    messages = [
        {"role": "system", "content": PROMPT.replace("{recent}", "; ".join(recent[-30:]) or "none").replace("{angle}", random.choice(ANGLES))},
        {"role": "user", "content": "Write one new script now. Output JSON only."},
    ]
    body = {"model": pick_model(), "temperature": 0.6, "messages": messages,
            "response_format": {"type": "json_object"},
            "reasoning_effort": "low", "max_completion_tokens": 6000}
    try:
        res = _call("/chat/completions", body)
    except RuntimeError as e:
        if "HTTP 400" not in str(e):
            raise
        del body["response_format"]  # some models reject JSON mode
        body.pop("reasoning_effort", None)
        res = _call("/chat/completions", body)
    text = res["choices"][0]["message"].get("content") or ""
    if "{" not in text:
        raise RuntimeError("empty reply, finish=" + str(res["choices"][0].get("finish_reason")))
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def validate(data):
    scenes = data["scenes"]
    assert len(scenes) == 4, "need 4 scenes"
    for s in scenes:
        if s.get("scene") not in TYPES:
            s["scene"] = "zoom"  # fallback only, spec is what gets drawn
        sp = s.get("spec")
        if not (isinstance(sp, dict) and scene_engine.check_scene(sp)[0]):
            s.pop("spec", None)
        assert 10 <= len(s["caption"]) <= 80, "bad caption length"
        render.fit_caption(s["caption"])
        s["label"] = str(s.get("label", ""))[:24]
    tags = [t if t.startswith("#") else "#" + t for t in data.get("hashtags", [])][:5]
    return scenes, tags


def generate(recent):
    """Returns (plan, hashtags, used_ai)."""
    if os.environ.get("GROQ_API_KEY"):
        for i in range(4):
            try:
                plan, tags = validate(ask_groq(recent))
                return plan, tags, True
            except Exception as e:
                print("script attempt failed:", str(e)[:150])
                time.sleep(30)
        raise SystemExit("Groq script failed 4 times - nothing posted.")
    print("No GROQ_API_KEY: using built-in test script (render only).")
    return render.DEFAULT_PLAN, ["#space", "#astronomy", "#facts"], False
