import { Component, OnInit } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { AuthService } from '../services/auth/auth.service';

@Component({
  selector: 'app-auth',
  templateUrl: './auth.component.html',
  standalone: true
})
export class AuthComponent implements OnInit {
  errorMessage = '';
  isGoogleLoading = false;

  constructor(
    private authService: AuthService,
    private router: Router,
    private route: ActivatedRoute
  ) {}

  ngOnInit(): void {
    if (this.authService.getCurrentUser()) {
      void this.router.navigateByUrl('/home');
    }
  }

  async onGoogleSignIn(): Promise<void> {
    this.clearMessages();
    this.isGoogleLoading = true;

    try {
      await this.authService.signInWithGoogle();
      const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl') || '/home';
      await this.router.navigateByUrl(returnUrl);
    } catch (error: any) {
      this.errorMessage = this.getErrorMessage(error);
    } finally {
      this.isGoogleLoading = false;
    }
  }

  clearMessages(): void {
    this.errorMessage = '';
  }

  private getErrorMessage(error: any): string {
    switch (error?.code) {
      case 'auth/popup-closed-by-user':
      case 'auth/cancelled-popup-request':
        return 'Sign-in cancelled. Please try again.';
      case 'auth/popup-blocked':
        return 'Please allow pop-ups for this site and try again.';
      case 'auth/network-request-failed':
        return 'Check your internet connection and try again.';
    }

    return error?.error?.detail?.error || 'Google sign-in failed. Please try again.';
  }
}
