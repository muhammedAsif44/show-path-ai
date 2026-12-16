import { expect, test, type Page } from '@playwright/test';

// The "backup arrow": the picture is a fake shared screen with a pure green button. We take a real
// screenshot, find the green pixels, and check the coral outline sits right around them, at several
// window sizes (letterbox and pillarbox) and after a resize. The screenshot is the independent truth.

type BoxPx = { x: number; y: number; width: number; height: number };

async function greenBox(page: Page): Promise<BoxPx | null> {
  const png = (await page.screenshot()).toString('base64');
  return page.evaluate(async (data) => {
    const image = new Image();
    image.src = `data:image/png;base64,${data}`;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext('2d')!;
    context.drawImage(image, 0, 0);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -1;
    let maxY = -1;
    for (let y = 0; y < canvas.height; y += 1) {
      for (let x = 0; x < canvas.width; x += 1) {
        const i = (y * canvas.width + x) * 4;
        if (pixels[i]! < 90 && pixels[i + 1]! > 190 && pixels[i + 2]! < 90) {
          minX = Math.min(minX, x);
          minY = Math.min(minY, y);
          maxX = Math.max(maxX, x);
          maxY = Math.max(maxY, y);
        }
      }
    }
    return maxX < 0 ? null : { x: minX, y: minY, width: maxX - minX + 1, height: maxY - minY + 1 };
  }, png);
}

async function outlineBox(page: Page): Promise<BoxPx> {
  const box = await page.getByTestId('video-arrow-outline').boundingBox();
  expect(box).not.toBeNull();
  return box!;
}

async function waitForPicture(page: Page) {
  await page.waitForFunction(() => {
    const video = document.querySelector('video');
    return video !== null && video.videoWidth === 1920 && video.readyState >= 2;
  });
  await expect(page.getByTestId('video-arrow-outline')).toBeVisible();
  await page.waitForTimeout(400); // let a frame be painted
}

async function expectOutlineAroundButton(page: Page) {
  const button = await greenBox(page);
  expect(button, 'the green button is visible in the screenshot').not.toBeNull();
  const outline = await outlineBox(page);
  const b = button!;
  // The outline is the button plus 4 px on each side: same centre (a few px for video scaling).
  expect(Math.abs(outline.x + outline.width / 2 - (b.x + b.width / 2))).toBeLessThan(4);
  expect(Math.abs(outline.y + outline.height / 2 - (b.y + b.height / 2))).toBeLessThan(4);
  // And it surrounds the button without being much bigger.
  expect(outline.x).toBeLessThanOrEqual(b.x + 1);
  expect(outline.y).toBeLessThanOrEqual(b.y + 1);
  expect(outline.x + outline.width).toBeGreaterThanOrEqual(b.x + b.width - 1);
  expect(outline.y + outline.height).toBeGreaterThanOrEqual(b.y + b.height - 1);
  expect(outline.width - b.width).toBeLessThan(16);
  expect(outline.height - b.height).toBeLessThan(16);
}

const SIZES = [
  { width: 1280, height: 800 }, // the frame is a little taller than the video: bars above and below
  { width: 1100, height: 1000 }, // clearly letterboxed
  { width: 1600, height: 620 }, // short and wide: bars left and right (pillarbox)
];

for (const size of SIZES) {
  test(`the arrow sits on the button at ${size.width}x${size.height}`, async ({ page }) => {
    await page.setViewportSize(size);
    await page.goto('/dev/video-arrow');
    await waitForPicture(page);
    await expectOutlineAroundButton(page);
  });
}

test('after resizing the window the arrow is still on the button', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/dev/video-arrow');
  await waitForPicture(page);
  await expectOutlineAroundButton(page);

  await page.setViewportSize({ width: 1000, height: 900 });
  await page.waitForTimeout(500);
  await expectOutlineAroundButton(page);

  await page.setViewportSize({ width: 1500, height: 650 });
  await page.waitForTimeout(500);
  await expectOutlineAroundButton(page);
});

test('the tip about the Helper is shown', async ({ page }) => {
  await page.goto('/dev/video-arrow');
  await expect(page.getByTestId('video-arrow-tip')).toHaveText(
    'Look here for arrows - or connect the Showpath Helper to see arrows on your real page.',
  );
});
