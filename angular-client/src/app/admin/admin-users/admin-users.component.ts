import { Component, Input, Output, EventEmitter } from '@angular/core';
import { faUserShield, faUserSlash } from '@fortawesome/free-solid-svg-icons';
import { CommonModule } from '@angular/common';
import { FontAwesomeModule } from '@fortawesome/angular-fontawesome';
import { LoadingSpinnerComponent } from '../../shared/loading-spinner/loading-spinner.component';

@Component({
  selector: 'app-admin-users',
  standalone: true,
  imports: [CommonModule, FontAwesomeModule, LoadingSpinnerComponent],
  templateUrl: './admin-users.component.html',
  styleUrls: ['./admin-users.component.css']
})
export class AdminUsersComponent {
  @Input() users: any[] = [];
  @Input() loading: boolean = false;
  @Input() error: string = '';
  @Output() toggleUserStatus = new EventEmitter<{userId: number, isActive: boolean}>();
  @Output() toggleAdminStatus = new EventEmitter<{userId: number, isAdmin: boolean}>();
  @Output() updateLlmProvider = new EventEmitter<{userId: number, llmProvider: 'gemini' | 'agy'}>();
  @Output() retryLoad = new EventEmitter<void>();

  // FontAwesome icons
  faUserShield = faUserShield;
  faUserSlash = faUserSlash;

  constructor() { }

  onToggleUserStatus(userId: number, isActive: boolean) {
    this.toggleUserStatus.emit({ userId, isActive });
  }

  onToggleAdminStatus(userId: number, isAdmin: boolean) {
    this.toggleAdminStatus.emit({ userId, isAdmin });
  }

  onUpdateLlmProvider(userId: number, event: Event) {
    const value = (event.target as HTMLSelectElement).value as 'gemini' | 'agy';
    this.updateLlmProvider.emit({ userId, llmProvider: value });
  }

  onRetryLoad() {
    this.retryLoad.emit();
  }
}
