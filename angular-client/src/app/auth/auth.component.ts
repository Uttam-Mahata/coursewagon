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
    const oauthStatus = this.route.snapshot.queryParamMap.get('oauth');
    const oauthError = this.route.snapshot.queryParamMap.get('oauth_error');

    if (oauthError) {
      this.errorMessage = oauthError;
      return;
    }

    if (oauthStatus === 'success') {
      this.isGoogleLoading = true;
      const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl') || '/home';
      void this.authService.completeGoogleOAuthLogin()
        .then(() => this.router.navigateByUrl(returnUrl))
        .catch((err) => {
          this.errorMessage = this.getErrorMessage(err);
        })
        .finally(() => {
          this.isGoogleLoading = false;
        });
      return;
    }

    if (this.authService.getCurrentUser()) {
      void this.router.navigateByUrl('/home');
    }
  }

  onGoogleSignIn(): void {
    this.clearMessages();
    this.isGoogleLoading = true;
    const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl') || '/home';
    this.authService.signInWithGoogle(returnUrl);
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
