# Presenter artwork

Each presenter is a small set of images that the desk swaps in time with her voice, like a PNGtuber. Make the images in any AI image generator, put them in the folders below and reload the page. A presenter without images keeps the drawn placeholder.

```
frontend/presenters/
  ava/     Ava Sterling, lead anchor (navy blazer)
  maya/    Maya Okafor, European football (emerald blazer)
  jess/    Jess Calloway, US sports (crimson blazer)
  sofia/   Sofia Reyes, panel C: world football (purple blazer)
  lena/    Lena Brooks, panel D: rugby & cricket (teal blazer)
```

## The files for each presenter

| File | What it shows | Needed? |
|---|---|---|
| `base.png` | Mouth closed, eyes open, friendly neutral face | Yes |
| `talk-1.png` | Mouth slightly open | Strongly recommended |
| `talk-2.png` | Mouth open, mid-word | Strongly recommended |
| `talk-3.png` | Mouth wide, on a big vowel ("ah") | Optional |
| `blink.png` | Eyes closed, mouth closed | Optional, but it makes her look alive |
| `smile.png` | Closed-mouth smile, shown now and then while she listens | Optional |

`.webp` and `.jpg` work too.

## The one rule that matters

**Every image of a presenter must be identical except for the mouth or eyes**: same size, same pose, same hair, same lighting, same everything. If anything else changes between frames, she'll jitter and flicker when she talks.

So don't generate each frame from scratch. Make `base.png` first, then make the others by **editing only the mouth or eyes** of that image. Use your generator's region-edit tool (Midjourney's *Vary (Region)*, Photoshop's *Generative Fill*, or any "inpaint" or "edit area" feature): select the mouth and ask for "mouth slightly open, speaking", and so on. If the tool insists on redrawing the whole picture, it's the wrong tool for this step.

## Size and framing

- Portrait 3:4, for example **900 × 1200**. All five the same size.
- Head and shoulders, facing the camera, centred. Leave a little space above the hair, and let the shoulders run off the bottom edge.
- **A transparent background is best**: run `base.png` through a background remover, then use the same cut-out for every frame. If you can't, use a plain very dark navy background (#0B111C) so it blends into the desk.

## Prompts

Use **one shared style line** for all five, so they look like the same show:

> *Style:* professional sports news presenter, head-and-shoulders portrait, facing camera, warm friendly expression, mouth closed, soft TV studio lighting, high-end broadcast look, plain dark navy background, 3:4 portrait

Then add each presenter's own description, for example:

- **Ava:** woman in her early 30s, long straight dark-brown hair with a side parting, navy tailored blazer over a white top, small gold earrings
- **Maya:** woman in her late 20s, Black, voluminous natural curly hair, emerald-green blazer, gold hoop earrings
- **Jess:** woman in her early 30s, blonde shoulder-length bob, crimson blazer, silver stud earrings
- **Sofia:** woman in her late 20s, Latina, long auburn hair in a sleek ponytail, purple blazer, small gold earrings
- **Lena:** woman in her early 30s, sleek black bob, teal blazer, small silver earrings

Change anything you like: age, look, style (illustrated, 3D-render or photoreal). Just keep all five in one style.

## Keep it safe to broadcast

- Make them clearly **adults, styled like professional broadcasters**.
- **Don't base anyone on a real person**: no celebrity names or real photos in the prompt. A lookalike invites likeness and impersonation complaints, and YouTube removes realistic fakes of real people.
- The desk shows an "AI PRESENTERS" label. Also tick YouTube's "altered or synthetic content" box when you go live.
- Check your image generator's licence allows commercial use on a monetised channel.
