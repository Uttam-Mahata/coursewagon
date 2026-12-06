import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';

type SpinnerSize = 'sm' | 'md' | 'lg';

@Component({
  selector: 'app-loading-spinner',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './loading-spinner.component.html',
})
export class LoadingSpinnerComponent {
  @Input() size: SpinnerSize = 'lg';
  @Input() fullPage: boolean = true;
  @Input() label: string = '';

  get containerClass(): string {
    const padding = this.fullPage ? ' py-24' : '';
    const gap = this.label ? ' gap-4' : '';
    return 'flex flex-col justify-center items-center' + padding + gap;
  }

  get ringClass(): string {
    const map: Record<SpinnerSize, string> = {
      sm: 'h-10 w-10 border-4',
      md: 'h-14 w-14 border-4',
      lg: 'h-16 w-16 border-4',
    };
    return map[this.size];
  }

  get innerClass(): string {
    const map: Record<SpinnerSize, string> = {
      sm: 'h-4 w-4',
      md: 'h-5 w-5',
      lg: 'h-6 w-6',
    };
    return map[this.size];
  }
}
