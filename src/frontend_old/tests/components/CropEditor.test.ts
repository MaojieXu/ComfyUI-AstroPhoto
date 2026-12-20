import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { nextTick } from 'vue';
import { RectEditor } from '../../src/node_components/crop/RectEditor';

function setup() {
  const onCommit=vi.fn();
  const onDraft=vi.fn();
  const view=mount(RectEditor,{attachTo:document.body,props:{
    size:[600,400], area:[100,100,200,150], src:'', editable:true, mask:true, onCommit,onDraft,
  }});
  const svg=view.element as SVGSVGElement;
  svg.style.cssText='width:300px;height:200px;';
  vi.spyOn(svg,'setPointerCapture').mockImplementation(()=>{});
  const send=(event:string,x:number,y:number,handle?:string)=>{
    const target=handle ? view.get('[data-handle="'+handle+'"]').element : svg;
    const p=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM()!);
    target.dispatchEvent(new PointerEvent(event,{bubbles:true,pointerId:42,clientX:p.x,clientY:p.y}));
  };
  return {view,svg,send,onDraft,onCommit};
}

test('crop drag updates only the draft until release and Escape cancels',async()=>{
  const {view,svg,send,onDraft,onCommit}=setup();
  try {
    expect(view.findAll('[data-handle]')).toHaveLength(9);
    expect(view.findAll('circle')).toHaveLength(0);
    expect(view.get('[data-handle="move"]').attributes('fill')).toBe('transparent');
    send('pointerdown',120,120,'move');
    send('pointermove',220,170);
    expect(onDraft).toHaveBeenCalledWith([200,150,200,150]);
    expect(onCommit).not.toHaveBeenCalled();
    svg.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
    send('pointerup',220,170);
    expect(onCommit).not.toHaveBeenCalled();
    send('pointerdown',300,250,'se');
    send('pointerup',510,300);
    expect(onCommit).toHaveBeenCalledExactlyOnceWith([100,100,410,200]);
    await view.setProps({editable:false});
    send('pointerdown',20,30);
    send('pointerup',160,180);
    expect(onCommit).toHaveBeenCalledTimes(1);
  } finally {view.unmount();}
});

test('native zoom keeps fixed screen corner length and converts back to full pixels',async()=>{
  const {view,svg,send,onCommit}=setup();
  try {
    svg.style.transform='scale(50)';
    await view.setProps({zoom:50});
    await nextTick();
    const corner=view.get('.ap-crop-corner').element as SVGPathElement;
    expect(corner.getBoundingClientRect().width).toBeCloseTo(12,1);
    send('pointerdown',320,230);
    send('pointerup',260,180);
    expect(onCommit).toHaveBeenCalledExactlyOnceWith([260,180,60,50]);
  } finally {view.unmount();}
});

test.each([
  ['se',298,248],['e',298,173],['ne',298,102],['n',198,102],
  ['nw',102,102],['w',102,173],['sw',102,248],['s',198,248],
] as const)('off-center click on %s never changes geometry', (handle,x,y)=>{
  const {view,send,onCommit}=setup();
  try {
    send('pointerdown',x,y,handle);
    send('pointerup',x,y);
    expect(onCommit).not.toHaveBeenCalled();
  } finally {view.unmount();}
});

test('resize is relative to the initial contact inside a handle',()=>{
  const {view,send,onCommit}=setup();
  try {
    send('pointerdown',298,248,'se');
    send('pointerup',308,258);
    expect(onCommit).toHaveBeenCalledExactlyOnceWith([100,100,210,160]);
  } finally {view.unmount();}
});
