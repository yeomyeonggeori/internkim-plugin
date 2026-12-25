export const hiddenTextStyle = "* { color: transparent !important; -webkit-text-fill-color: transparent !important; -webkit-text-stroke-width: 0 !important; text-shadow: none !important; }";

const sampleOffsets = [[0, 0], [-0.25, 0], [0.25, 0], [0, -0.25], [0, 0.25]];

function onWhite(data, offset) {
  const alpha = data[offset + 3] / 255;
  const channel = (index) => data[offset + index] * alpha + 255 * (1 - alpha);
  return { red: channel(0), green: channel(1), blue: channel(2), alpha: 1 };
}

export function createBackdropSampler(data, { width, height }) {
  const colorAt = (x, y) => {
    const column = Math.min(width - 1, Math.max(0, Math.floor(x)));
    const row = Math.min(height - 1, Math.max(0, Math.floor(y)));
    return onWhite(data, (row * width + column) * 4);
  };
  return (rect) => sampleOffsets.map(([across, down]) => colorAt((rect.left + rect.right) / 2 + across * rect.width, (rect.top + rect.bottom) / 2 + down * rect.height));
}
