import { TestBed } from '@angular/core/testing';
import { UiIconComponent } from './ui-icon.component';

describe('UiIconComponent', () => {
  it('updates the sprite reference when the icon name changes', () => {
    const fixture = TestBed.createComponent(UiIconComponent);
    fixture.componentRef.setInput('name', 'moon');
    fixture.detectChanges();

    const use: SVGUseElement = fixture.nativeElement.querySelector('use');
    expect(use.getAttribute('href')).toBe('icons/lucide.svg#moon');

    fixture.componentRef.setInput('name', 'sun');
    fixture.detectChanges();
    expect(use.getAttribute('href')).toBe('icons/lucide.svg#sun');
    expect(use.ownerSVGElement?.getAttribute('aria-hidden')).toBe('true');
  });
});
