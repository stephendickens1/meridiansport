// Minimal SVG ball icons per sport (40x40 viewBox).
const S = (inner) => `<svg viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg">${inner}</svg>`;

export const BALLS = {
  soccer: S(`<circle cx="20" cy="20" r="18" fill="#fff" stroke="#111" stroke-width="1.5"/>
    <polygon points="20,12 27,17 24.5,25 15.5,25 13,17" fill="#111"/>
    <path d="M20 12V3 M27 17l8-3 M24.5 25l5 7 M15.5 25l-5 7 M13 17l-8-3" stroke="#111" stroke-width="1.5"/>`),
  nfl: S(`<ellipse cx="20" cy="20" rx="18" ry="11" fill="#8B4513" stroke="#3b1d07" stroke-width="1.5" transform="rotate(-30 20 20)"/>
    <path d="M13 23 L27 17" stroke="#fff" stroke-width="2"/>
    <path d="M16 18.5l2 3.5 M19 17.3l2 3.5 M22 16l2 3.5" stroke="#fff" stroke-width="1.6"/>`),
  nba: S(`<circle cx="20" cy="20" r="18" fill="#e8742a" stroke="#3a1a05" stroke-width="1.5"/>
    <path d="M2 20h36 M20 2v36 M7 7c7 6 7 20 0 26 M33 7c-7 6-7 20 0 26" fill="none" stroke="#3a1a05" stroke-width="1.5"/>`),
  mlb: S(`<circle cx="20" cy="20" r="18" fill="#fafafa" stroke="#999" stroke-width="1.2"/>
    <path d="M9 6c5 7 5 21 0 28 M31 6c-5 7-5 21 0 28" fill="none" stroke="#d22" stroke-width="1.6" stroke-dasharray="2 2"/>`),
  nhl: S(`<ellipse cx="20" cy="24" rx="17" ry="7" fill="#111"/><rect x="3" y="16" width="34" height="8" fill="#111"/>
    <ellipse cx="20" cy="16" rx="17" ry="7" fill="#2b2b2b" stroke="#555" stroke-width="1"/>`),
  rugby: S(`<ellipse cx="20" cy="20" rx="18" ry="11.5" fill="#f4f1e8" stroke="#333" stroke-width="1.5" transform="rotate(-30 20 20)"/>
    <path d="M10 25c6-1 14-8 20-10" stroke="#c0392b" stroke-width="2.2" fill="none"/>`),
  cricket: S(`<circle cx="20" cy="20" r="18" fill="#b3122a" stroke="#5a0814" stroke-width="1.5"/>
    <path d="M8 8c8 7 16 17 24 24" stroke="#fff" stroke-width="1.4" stroke-dasharray="2 2" fill="none"/>
    <path d="M10 6c8 7 16 17 24 24" stroke="#fff" stroke-width="1.4" stroke-dasharray="2 2" fill="none"/>`),
};
BALLS.cfl = BALLS.nfl;

export const ballFor = (sport) => BALLS[sport] || BALLS.soccer;
