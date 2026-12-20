// "PNGtuber" rig: a presenter made of a few same-size images that are swapped in time with her voice.
//
// Put the images in frontend/presenters/<id>/ (ava, maya, jess, sofia, lena), all exactly the same size and pose:
//   base.png        mouth closed, eyes open            (required)
//   talk-1.png      mouth slightly open                 (optional, strongly recommended)
//   talk-2.png      mouth open, mid-word                (optional, strongly recommended)
//   talk-3.png      mouth wide, on a big vowel          (optional)
//   blink.png       eyes closed, mouth closed           (optional)
//   smile.png       closed-mouth smile, used while listening now and then (optional)
// .webp and .jpg work too. If base is missing, the desk keeps the drawn placeholder for that presenter.

const FRAMES = ["base", "talk-1", "talk-2", "talk-3", "blink", "smile"];
const EXTS = ["png", "webp", "jpg"];

function probe(src) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

async function findFrame(id, name) {
  for (const ext of EXTS) {
    const img = await probe(`/presenters/${id}/${name}.${ext}`);
    if (img) return img;
  }
  return null;
}

/** Load a presenter's frames; null when she has no artwork yet. */
export async function loadRig(id) {
  const base = await findFrame(id, "base");
  if (!base) return null;
  const found = { base };
  await Promise.all(FRAMES.slice(1).map(async (f) => { const img = await findFrame(id, f); if (img) found[f] = img; }));
  // talking frames from quietest to loudest; fall back gracefully if only some exist
  const talk = ["talk-1", "talk-2", "talk-3"].filter((f) => found[f]);
  return { id, frames: found, talk, current: "base" };
}

/** Build the DOM for a rig inside `host`: one <img> per frame, stacked; only the current one is shown. */
export function mountRig(rig, host) {
  const wrap = document.createElement("div");
  wrap.className = "rig";
  for (const [name, img] of Object.entries(rig.frames)) {
    img.className = "rig-frame" + (name === "base" ? " on" : "");
    img.dataset.frame = name;
    img.alt = "";
    img.draggable = false;
    wrap.appendChild(img);
  }
  host.prepend(wrap);
  rig.el = wrap;
  return wrap;
}

/** Pick the frame for this instant: mouth from the voice level (0..1), blink, the odd listening smile. */
export function setRigFrame(rig, level, blinking, smiling) {
  let name = "base";
  if (level > 0.08 && rig.talk.length) {
    const i = Math.min(rig.talk.length - 1, Math.floor(((level - 0.08) / 0.92) * rig.talk.length * 1.15));
    name = rig.talk[i];
  } else if (blinking && rig.frames.blink) name = "blink";
  else if (smiling && rig.frames.smile) name = "smile";
  if (name === rig.current) return;
  rig.el.querySelector(`[data-frame="${rig.current}"]`)?.classList.remove("on");
  rig.el.querySelector(`[data-frame="${name}"]`)?.classList.add("on");
  rig.current = name;
}
