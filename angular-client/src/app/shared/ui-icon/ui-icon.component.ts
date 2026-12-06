import { Component, input } from '@angular/core';

type IconName =
  | 'arrow-right'
  | 'book-open'
  | 'chart-no-axes-combined'
  | 'graduation-cap'
  | 'layers'
  | 'log-in'
  | 'log-out'
  | 'menu'
  | 'moon'
  | 'search'
  | 'shield-check'
  | 'sparkles'
  | 'sun'
  | 'user-plus'
  | 'user-round'
  | 'x'
  | 'brain'
  | 'key-round'
  | 'workflow'
  | 'chevron-right'
  | 'mail'
  | 'phone';

@Component({
  selector: 'app-ui-icon',
  template: `
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"
      stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">
      <use [attr.href]="'icons/lucide.svg#' + name()"></use>
    </svg>
  `,
  styles: `
    :host {
      display: inline-flex;
      flex: none;
      inline-size: 1.25em;
      block-size: 1.25em;
      vertical-align: middle;
    }

    svg {
      inline-size: 100%;
      block-size: 100%;
    }
  `
})
export class UiIconComponent {
  readonly name = input.required<IconName>();
}
