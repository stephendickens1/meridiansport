// Stylised, illustrated presenters (original characters, not likenesses of real people).
// Each is one SVG: the mouth opening, lower lip, blinks and head movement are driven from desk.js.

export const LOOKS = {
  ava:   { skin: "#E9B99A", shade: "#D49C7C", hair: "#3B2418", hairHi: "#5A3826", style: "long",   blazer: "#1E3A8A", lapel: "#172B66", lip: "#B5545C", eye: "#4B3621", accent: "#38BDF8", earring: "#F8E7B0" },
  maya:  { skin: "#8D5A3B", shade: "#744628", hair: "#17110E", hairHi: "#2B201A", style: "curly",  blazer: "#065F46", lapel: "#044734", lip: "#7E2F3A", eye: "#2A1A10", accent: "#10B981", earring: "#F5C451" },
  jess:  { skin: "#F2CDB2", shade: "#DEB094", hair: "#D9A65B", hairHi: "#EBC27E", style: "bob",    blazer: "#9F1239", lapel: "#7C0E2C", lip: "#C2566A", eye: "#3E6A8C", accent: "#FB7185", earring: "#E2E8F0" },
  lena:  { skin: "#F0C7A6", shade: "#DBA988", hair: "#111827", hairHi: "#2B3445", style: "bob",    blazer: "#0F766E", lapel: "#0B5A54", lip: "#B4505E", eye: "#2F4B3A", accent: "#2DD4BF", earring: "#E2E8F0" },
  sofia: { skin: "#C98E68", shade: "#B27753", hair: "#6B2A17", hairHi: "#8C3B22", style: "pony",   blazer: "#5B21B6", lapel: "#46198C", lip: "#A33F4D", eye: "#3D2A14", accent: "#A78BFA", earring: "#F8E7B0" },
};

function hairBack(L) {
  switch (L.style) {
    case "long":
      return `<path d="M56 86 C50 30 150 30 144 86 L152 182 C138 190 122 178 120 156 L80 156 C78 178 62 190 48 182 Z" fill="${L.hair}"/>`;
    case "bob":
      return `<path d="M58 88 C52 32 148 32 142 88 L146 132 C132 140 122 132 120 122 L80 122 C78 132 68 140 54 132 Z" fill="${L.hair}"/>`;
    case "curly":
      return [[100, 60, 50], [62, 80, 24], [138, 80, 24], [60, 112, 22], [140, 112, 22], [70, 140, 18], [130, 140, 18], [78, 46, 22], [122, 46, 22]]
        .map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${L.hair}"/>`).join("");
    case "pony":
      return `<path d="M58 90 C52 34 148 34 142 90 L140 108 L60 108 Z" fill="${L.hair}"/>
        <path d="M136 70 C172 78 170 140 150 176 C146 150 150 118 132 98 Z" fill="${L.hair}"/>
        <path d="M140 76 C160 90 160 130 152 160" stroke="${L.hairHi}" stroke-width="3" fill="none" opacity=".6"/>`;
  }
  return "";
}

function hairFront(L) {
  switch (L.style) {
    case "long":
      return `<path d="M63 96 C56 34 144 34 137 96 C134 76 124 62 108 60 C112 66 112 72 110 76 C96 64 76 66 63 96 Z" fill="${L.hair}"/>
        <path d="M78 58 C92 48 118 48 130 62" stroke="${L.hairHi}" stroke-width="3" fill="none" opacity=".5" stroke-linecap="round"/>`;
    case "bob":
      return `<path d="M62 100 C54 34 146 34 138 100 C136 84 130 74 120 70 C104 76 86 76 70 70 C66 78 63 88 62 100 Z" fill="${L.hair}"/>
        <path d="M76 58 C92 48 116 48 128 58" stroke="${L.hairHi}" stroke-width="3" fill="none" opacity=".55" stroke-linecap="round"/>`;
    case "curly":
      return [[78, 54, 14], [96, 48, 15], [116, 50, 14], [132, 62, 12], [66, 66, 12]]
        .map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${L.hair}"/>`).join("") +
        `<path d="M82 46 C92 40 108 40 118 46" stroke="${L.hairHi}" stroke-width="3" fill="none" opacity=".45" stroke-linecap="round"/>`;
    case "pony":
      return `<path d="M64 94 C56 36 144 36 136 88 C126 68 108 60 90 64 C78 68 68 78 64 94 Z" fill="${L.hair}"/>
        <path d="M78 58 C94 48 118 50 130 62" stroke="${L.hairHi}" stroke-width="3" fill="none" opacity=".5" stroke-linecap="round"/>`;
  }
  return "";
}

const eye = (x, L) => `
  <g class="eye" style="transform-origin:${x}px 90px">
    <ellipse cx="${x}" cy="90" rx="7" ry="4.6" fill="#FBFAF8"/>
    <circle cx="${x}" cy="90.4" r="3.4" fill="${L.eye}"/>
    <circle cx="${x}" cy="90.4" r="1.5" fill="#0B0B0B"/>
    <circle cx="${x + 1.2}" cy="89.2" r=".9" fill="#fff"/>
    <path d="M${x - 8} 89 Q${x} 83.5 ${x + 8} 89" stroke="#1C1410" stroke-width="1.8" fill="none" stroke-linecap="round"/>
    <path d="M${x + 6.5} 87.4 l2.4 -1.6 M${x + 4} 85.8 l1.6 -2" stroke="#1C1410" stroke-width="1.1" stroke-linecap="round"/>
  </g>`;

/** SVG markup for one presenter. */
export function presenterSVG(id) {
  const L = LOOKS[id];
  return `<svg viewBox="22 18 156 202" class="avatar" aria-hidden="true">
    <defs>
      <radialGradient id="bg-${id}" cx="50%" cy="38%" r="70%">
        <stop offset="0" stop-color="${L.accent}" stop-opacity=".22"/><stop offset="1" stop-color="#0A0E16" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <g class="body">
      <rect x="89" y="120" width="22" height="34" rx="8" fill="${L.shade}"/>
      <path d="M16 220 C20 170 54 152 100 150 C146 152 180 170 184 220 Z" fill="${L.blazer}"/>
      <path d="M86 150 L100 186 L114 150 Z" fill="#F1F5F9"/>
      <path d="M86 150 L74 160 L95 202 L100 186 Z M114 150 L126 160 L105 202 L100 186 Z" fill="${L.lapel}"/>
    </g>
    <g class="head">
      ${hairBack(L)}
      <ellipse cx="100" cy="92" rx="35" ry="42" fill="${L.skin}"/>
      <path d="M68 104 C72 126 86 134 100 134 C114 134 128 126 132 104 C126 122 114 130 100 130 C86 130 74 122 68 104 Z" fill="${L.shade}" opacity=".45"/>
      <ellipse cx="65" cy="96" rx="5" ry="8" fill="${L.skin}"/><ellipse cx="135" cy="96" rx="5" ry="8" fill="${L.skin}"/>
      <circle cx="65" cy="106" r="2.6" fill="${L.earring}"/><circle cx="135" cy="106" r="2.6" fill="${L.earring}"/>
      <ellipse cx="80" cy="106" rx="7" ry="4" fill="${L.lip}" opacity=".16"/><ellipse cx="120" cy="106" rx="7" ry="4" fill="${L.lip}" opacity=".16"/>
      <path d="M78 80 Q86 75 94 79" stroke="#2A1D15" stroke-width="2.4" fill="none" stroke-linecap="round"/>
      <path d="M106 79 Q114 75 122 80" stroke="#2A1D15" stroke-width="2.4" fill="none" stroke-linecap="round"/>
      ${eye(86, L)}${eye(114, L)}
      <path d="M100 96 Q97 106 99 108 Q101 109 103 108" stroke="${L.shade}" stroke-width="1.8" fill="none" stroke-linecap="round"/>
      <ellipse class="mouth" cx="100" cy="117.5" rx="7.2" ry="0.6" fill="#4A1A20"/>
      <path d="M90 117 Q95 113.2 100 115 Q105 113.2 110 117 Q100 118.6 90 117 Z" fill="${L.lip}"/>
      <path class="lip-low" d="M91 117.6 Q100 124 109 117.6 Q100 120.2 91 117.6 Z" fill="${L.lip}"/>
      ${hairFront(L)}
    </g>
  </svg>`;
}
