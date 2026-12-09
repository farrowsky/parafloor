// The tool's name, in one place. The Python side mirrors it in server/service.py (APP_NAME); the static fallbacks in
// index.html, the launchers and the docs repeat it as text.
export const APP_NAME = 'ParaFloor';
export const APP_TAGLINE = 'Parametric footfall vibration and embodied carbon for steel floors';

// The paper, in one place, as published. Every citation in the app (About, the start dialog, the report, the figure
// credit) reads it.
export const PAPER = {
  authors: 'S. D. Farrow, N. Brown, R. Solnosky',
  short: 'Farrow, Brown and Solnosky',
  title: 'Carbon-efficient design strategies for mitigating footfall vibration in steel-framed floor systems',
  journal: 'Engineering Structures',
  year: 2027,
  volume: '373',
  article: '124210',
  doi: '10.1016/j.engstruct.2026.124210',
};
// the journal's own form: "Engineering Structures 373 (2027) 124210"
export const paperSource = () => `${PAPER.journal} ${PAPER.volume} (${PAPER.year}) ${PAPER.article}`;
export const paperLink = () => `https://doi.org/${PAPER.doi}`;
// full citation; `links` makes the DOI a link (plain text in the printed report)
export function paperCite({ links = true } = {}) {
  const doi = links ? `<a href="${paperLink()}" target="_blank" rel="noopener">https://doi.org/${PAPER.doi}</a>` : `https://doi.org/${PAPER.doi}`;
  return `${PAPER.authors}, <i>${PAPER.title}</i>, ${paperSource()}. ${doi}`;
}
