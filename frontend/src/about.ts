import { html, svg, type TemplateResult } from "lit";

/** Settings → About: version, links and how to support ZEPHYR. */
export const DONATE_URL = "https://ko-fi.com/cardinal808";
export const REPO_URL = "https://github.com/cardinal808/zephyr";

/** QR code of {@link DONATE_URL}, generated once (29 × 29 modules, level M). */
const QR_SIZE = 29;
const QR_PATH =
  "M0 0h7v1h-7zM8 0h1v1h-1zM10 0h1v1h-1zM12 0h3v1h-3zM16 0h3v1h-3zM22 0h7v1h-7zM0 1h1v1h-1zM6 1h1v1h-1zM9 1h7v1h-7zM18 1h3v1h-3zM22 1h1v1h-1zM28 1h1v1h-1zM0 2h1v1h-1zM2 2h3v1h-3zM6 2h1v1h-1zM9 2h1v1h-1zM11 2h1v1h-1zM14 2h1v1h-1zM17 2h2v1h-2zM20 2h1v1h-1zM22 2h1v1h-1zM24 2h3v1h-3zM28 2h1v1h-1zM0 3h1v1h-1zM2 3h3v1h-3zM6 3h1v1h-1zM8 3h5v1h-5zM18 3h1v1h-1zM22 3h1v1h-1zM24 3h3v1h-3zM28 3h1v1h-1zM0 4h1v1h-1zM2 4h3v1h-3zM6 4h1v1h-1zM8 4h1v1h-1zM10 4h1v1h-1zM12 4h1v1h-1zM17 4h2v1h-2zM22 4h1v1h-1zM24 4h3v1h-3zM28 4h1v1h-1zM0 5h1v1h-1zM6 5h1v1h-1zM8 5h2v1h-2zM11 5h2v1h-2zM16 5h2v1h-2zM19 5h2v1h-2zM22 5h1v1h-1zM28 5h1v1h-1zM0 6h7v1h-7zM8 6h1v1h-1zM10 6h1v1h-1zM12 6h1v1h-1zM14 6h1v1h-1zM16 6h1v1h-1zM18 6h1v1h-1zM20 6h1v1h-1zM22 6h7v1h-7zM8 7h2v1h-2zM11 7h1v1h-1zM13 7h1v1h-1zM15 7h3v1h-3zM19 7h1v1h-1zM0 8h1v1h-1zM4 8h1v1h-1zM6 8h3v1h-3zM11 8h1v1h-1zM13 8h1v1h-1zM17 8h1v1h-1zM19 8h1v1h-1zM21 8h5v1h-5zM28 8h1v1h-1zM0 9h1v1h-1zM2 9h3v1h-3zM7 9h2v1h-2zM10 9h5v1h-5zM16 9h1v1h-1zM18 9h1v1h-1zM22 9h7v1h-7zM2 10h6v1h-6zM16 10h2v1h-2zM20 10h2v1h-2zM23 10h2v1h-2zM28 10h1v1h-1zM0 11h4v1h-4zM5 11h1v1h-1zM8 11h3v1h-3zM12 11h1v1h-1zM14 11h1v1h-1zM17 11h2v1h-2zM22 11h1v1h-1zM25 11h1v1h-1zM27 11h2v1h-2zM0 12h2v1h-2zM3 12h1v1h-1zM6 12h3v1h-3zM13 12h5v1h-5zM19 12h2v1h-2zM27 12h1v1h-1zM0 13h1v1h-1zM2 13h1v1h-1zM4 13h2v1h-2zM7 13h2v1h-2zM10 13h3v1h-3zM17 13h2v1h-2zM22 13h7v1h-7zM0 14h2v1h-2zM3 14h5v1h-5zM11 14h5v1h-5zM17 14h2v1h-2zM20 14h1v1h-1zM25 14h2v1h-2zM28 14h1v1h-1zM1 15h3v1h-3zM5 15h1v1h-1zM7 15h1v1h-1zM10 15h2v1h-2zM13 15h1v1h-1zM15 15h3v1h-3zM19 15h1v1h-1zM21 15h1v1h-1zM24 15h1v1h-1zM27 15h2v1h-2zM2 16h1v1h-1zM5 16h2v1h-2zM8 16h2v1h-2zM11 16h1v1h-1zM13 16h1v1h-1zM17 16h5v1h-5zM27 16h1v1h-1zM0 17h2v1h-2zM4 17h1v1h-1zM7 17h1v1h-1zM9 17h6v1h-6zM16 17h2v1h-2zM22 17h1v1h-1zM24 17h2v1h-2zM27 17h2v1h-2zM2 18h1v1h-1zM4 18h3v1h-3zM9 18h1v1h-1zM11 18h1v1h-1zM16 18h2v1h-2zM20 18h3v1h-3zM24 18h1v1h-1zM26 18h1v1h-1zM28 18h1v1h-1zM2 19h4v1h-4zM7 19h4v1h-4zM14 19h1v1h-1zM17 19h1v1h-1zM19 19h2v1h-2zM24 19h1v1h-1zM27 19h2v1h-2zM0 20h4v1h-4zM5 20h6v1h-6zM13 20h6v1h-6zM20 20h6v1h-6zM28 20h1v1h-1zM8 21h1v1h-1zM11 21h1v1h-1zM19 21h2v1h-2zM24 21h1v1h-1zM28 21h1v1h-1zM0 22h7v1h-7zM8 22h1v1h-1zM11 22h5v1h-5zM17 22h1v1h-1zM19 22h2v1h-2zM22 22h1v1h-1zM24 22h3v1h-3zM28 22h1v1h-1zM0 23h1v1h-1zM6 23h1v1h-1zM9 23h1v1h-1zM11 23h1v1h-1zM13 23h1v1h-1zM15 23h3v1h-3zM20 23h1v1h-1zM24 23h1v1h-1zM28 23h1v1h-1zM0 24h1v1h-1zM2 24h3v1h-3zM6 24h1v1h-1zM8 24h1v1h-1zM12 24h2v1h-2zM17 24h9v1h-9zM27 24h2v1h-2zM0 25h1v1h-1zM2 25h3v1h-3zM6 25h1v1h-1zM10 25h2v1h-2zM14 25h1v1h-1zM16 25h2v1h-2zM20 25h2v1h-2zM27 25h1v1h-1zM0 26h1v1h-1zM2 26h3v1h-3zM6 26h1v1h-1zM9 26h3v1h-3zM13 26h2v1h-2zM16 26h2v1h-2zM19 26h3v1h-3zM25 26h4v1h-4zM0 27h1v1h-1zM6 27h1v1h-1zM9 27h2v1h-2zM12 27h1v1h-1zM17 27h1v1h-1zM20 27h1v1h-1zM24 27h2v1h-2zM27 27h2v1h-2zM0 28h7v1h-7zM8 28h2v1h-2zM12 28h1v1h-1zM15 28h1v1h-1zM18 28h1v1h-1zM20 28h3v1h-3zM25 28h1v1h-1zM27 28h1v1h-1z";

export function donateQr(): TemplateResult {
  return html`<svg
    class="qr"
    viewBox="-2 -2 ${QR_SIZE + 4} ${QR_SIZE + 4}"
    role="img"
    aria-label="QR: ${DONATE_URL}"
    shape-rendering="crispEdges"
  >
    ${svg`<rect x="-2" y="-2" width=${QR_SIZE + 4} height=${QR_SIZE + 4} fill="#fff"></rect><path d=${QR_PATH} fill="#000"></path>`}
  </svg>`;
}
