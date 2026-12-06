import { Component, OnInit } from '@angular/core';
import { AuthService } from '../services/auth/auth.service';
import { Router, RouterModule } from '@angular/router';
import { FormGroup, FormBuilder, Validators, ReactiveFormsModule, FormsModule } from '@angular/forms';
import {
  faEnvelope, faCheckCircle, faTimesCircle,
  faExclamationCircle, faTimes,
  faSave, faUser,
  faCalendar, faShieldAlt, faEdit, faCamera, faUserTag, faKey, faTrash
} from '@fortawesome/free-solid-svg-icons';

import { FontAwesomeModule } from '@fortawesome/angular-fontawesome';

@Component({
    selector: 'app-profile',
    
    templateUrl: './profile.component.html',
    styleUrls: ['./profile.component.scss'],
    standalone: true,
    imports: [ReactiveFormsModule, FormsModule, FontAwesomeModule, RouterModule]
})
export class ProfileComponent implements OnInit {
  // FontAwesome icons
  faEnvelope = faEnvelope;
  faCheckCircle = faCheckCircle;
  faTimesCircle = faTimesCircle;
  faExclamationCircle = faExclamationCircle;
  faTimes = faTimes;
  faSave = faSave;
  faUser = faUser;
  faCalendar = faCalendar;
  faShieldAlt = faShieldAlt;
  faEdit = faEdit;
  faCamera = faCamera;
  faUserTag = faUserTag;
  faKey = faKey;
  faTrash = faTrash;

  user: any = null;
  successMessage: string = '';
  errorMessage: string = '';
  isLoading: {[key: string]: boolean} = {
    profileUpdate: false
  };

  // Forms
  profileForm: FormGroup;

  // UI State
  isEditingProfile = false;

  // API Key state
  apiKeyInput = '';
  showApiKeyInput = false;
  isLoadingApiKey = false;

  constructor(
    private authService: AuthService,
    private router: Router,
    private fb: FormBuilder
  ) {
    // Initialize profile edit form
    this.profileForm = this.fb.group({
      first_name: ['', [Validators.required]],
      last_name: ['', [Validators.required]],
      bio: [''],
      role: ['both', [Validators.required]]
    });
  }

  ngOnInit(): void {
    console.log('Profile component initialized');

    this.authService.currentUser$.subscribe(user => {
      this.user = user;
      console.log('Current user in profile:', user);

      // Populate profile form when user data is available
      if (user) {
        this.profileForm.patchValue({
          first_name: user.first_name || '',
          last_name: user.last_name || '',
          bio: user.bio || '',
          role: user.role || 'both'
        });
      }
    });

    // Check if user is logged in
    const currentUser = this.authService.getCurrentUser();
    if (!currentUser) {
      console.log('No user found, redirecting to login');
      this.errorMessage = 'You need to log in first';
      setTimeout(() => {
        this.router.navigate(['/auth']);
      }, 2000);
    } else {
      // Get the current user
      this.user = currentUser;
    }
  }

  clearMessages(): void {
    this.successMessage = '';
    this.errorMessage = '';
  }

  // Profile editing functions
  toggleEditProfile(): void {
    this.isEditingProfile = !this.isEditingProfile;
    if (!this.isEditingProfile) {
      // Reset form when canceling
      this.profileForm.patchValue({
        first_name: this.user?.first_name || '',
        last_name: this.user?.last_name || '',
        bio: this.user?.bio || '',
        role: this.user?.role || 'both'
      });
    }
  }

  updateProfile(): void {
    if (this.profileForm.invalid) {
      return;
    }

    this.isLoading['profileUpdate'] = true;
    this.clearMessages();

    const profileData = this.profileForm.value;

    this.authService.updateProfile(profileData).subscribe({
      next: (response) => {
        this.successMessage = 'Profile updated successfully';
        this.isLoading['profileUpdate'] = false;
        this.isEditingProfile = false;
        // The user data will be automatically updated via currentUser$ subscription
      },
      error: (err) => {
        this.errorMessage = err.error?.error || 'Failed to update profile';
        this.isLoading['profileUpdate'] = false;
      }
    });
  }

  saveApiKey(): void {
    if (!this.apiKeyInput.trim()) return;
    this.isLoadingApiKey = true;
    this.clearMessages();
    this.authService.setApiKey(this.apiKeyInput.trim()).subscribe({
      next: () => {
        this.successMessage = 'Gemini API key saved successfully.';
        this.isLoadingApiKey = false;
        this.showApiKeyInput = false;
        this.apiKeyInput = '';
      },
      error: (err) => {
        this.errorMessage = err.error?.error || 'Failed to save API key.';
        this.isLoadingApiKey = false;
      }
    });
  }

  removeApiKey(): void {
    this.isLoadingApiKey = true;
    this.clearMessages();
    this.authService.deleteApiKey().subscribe({
      next: () => {
        this.successMessage = 'Gemini API key removed.';
        this.isLoadingApiKey = false;
      },
      error: (err) => {
        this.errorMessage = err.error?.error || 'Failed to remove API key.';
        this.isLoadingApiKey = false;
      }
    });
  }

  getRoleDisplayName(role: string): string {
    const roleMap: {[key: string]: string} = {
      'creator': 'Creator',
      'learner': 'Learner',
      'both': 'Creator & Learner'
    };
    return roleMap[role] || role;
  }

  getRoleBadgeClass(role: string): string {
    const classMap: {[key: string]: string} = {
      'creator': 'bg-purple-100 text-purple-800',
      'learner': 'bg-green-100 text-green-800',
      'both': 'bg-blue-100 text-blue-800'
    };
    return classMap[role] || 'bg-gray-100 text-gray-800';
  }

  formatDate(dateString: string): string {
    if (!dateString) return 'N/A';
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'long',
      day: 'numeric'
    });
  }
}
