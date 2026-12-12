import { expect, it } from 'vitest';
import { pointInImage } from '../../../astrophoto_software/siril/frontend/CropRegion';

it('maps the displayed image bounds to full resolution coordinates', () => {
    const bounds = { left: 175, top: 90, width: 320, height: 120 };
    expect(pointInImage(175, 90, bounds, 4096, 1536)).toEqual([0, 0]);
    expect(pointInImage(255, 150, bounds, 4096, 1536)).toEqual([1024, 768]);
    expect(pointInImage(495, 210, bounds, 4096, 1536)).toEqual([4096, 1536]);
});
