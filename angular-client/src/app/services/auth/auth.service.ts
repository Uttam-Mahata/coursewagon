import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, throwError, lastValueFrom } from 'rxjs';
import { tap, catchError, finalize } from 'rxjs/operators';
import { environment } from '../../../environments/environment';
import { Router } from '@angular/router';
import { FirebaseAuthService } from '../firebase-auth.service';

@Injectable({
  providedIn: 'root'
})
export class AuthService {
  private authUrl = environment.authApiUrl;
  private userKey = 'current_user';  // Still store user data for convenience

  // Observable sources
  private currentUserSource = new BehaviorSubject<any>(this.getInitialUser());
  private isLoggedInSource = new BehaviorSubject<boolean>(this.getInitialAuthState());
  private isCheckingAuthSource = new BehaviorSubject<boolean>(false);

  // Observable streams
  currentUser$ = this.currentUserSource.asObservable();
  isLoggedIn$ = this.isLoggedInSource.asObservable();
  isCheckingAuth$ = this.isCheckingAuthSource.asObservable();

  constructor(
    private http: HttpClient,
    private router: Router,
    private firebaseAuthService: FirebaseAuthService
  ) {
    // Initialize from localStorage immediately (synchronous - no flash!)
    // Auth state is verified on protected routes via guards
    // No need to check on every app load - prevents unwanted redirects
    const userStr = localStorage.getItem(this.userKey);
    if (userStr) {
      const user = JSON.parse(userStr);
      this.currentUserSource.next(user);
      this.isLoggedInSource.next(true);
    }
  }

  /**
   * Get initial auth state from localStorage (synchronous)
   * This prevents the flash of unauthenticated content on page load
   */
  private getInitialAuthState(): boolean {
    const userStr = localStorage.getItem(this.userKey);
    return userStr !== null;
  }

  /**
   * Get initial user data from localStorage (synchronous)
   */
  private getInitialUser(): any {
    const userStr = localStorage.getItem(this.userKey);
    return userStr ? JSON.parse(userStr) : null;
  }

  checkAuthState(): void {
    // Set checking flag to true
    this.isCheckingAuthSource.next(true);

    // Always verify with backend to check if HttpOnly cookie is still valid
    // Don't trust localStorage alone as cookies might have been deleted
    this.http.get(`${this.authUrl}/profile`, { withCredentials: true }).subscribe({
      next: (userData: any) => {
        // Valid session - store/update user data
        this.storeUser(userData);
        this.isCheckingAuthSource.next(false);
        console.log('Auth state checked - User is logged in', {user: userData});
      },
      error: () => {
        // No valid session - clear any stale data
        this.clearAuthData();
        this.isCheckingAuthSource.next(false);
        console.log('Auth state checked - User is not logged in');
      }
    });
  }

  logout(): void {
    void this.firebaseAuthService.signOut().catch(error => {
      console.error('Google sign-out error:', error);
    });

    this.http.post(`${this.authUrl}/logout`, {}, { withCredentials: true }).pipe(
      finalize(() => {
        this.clearAuthData();
        void this.router.navigate(['/auth']);
      })
    ).subscribe({
      error: error => console.error('Logout error:', error)
    });
  }

  getCurrentUser(): any {
    const userStr = localStorage.getItem(this.userKey);
    return userStr ? JSON.parse(userStr) : null;
  }

  updateProfile(profileData: any): Observable<any> {
    return this.http.put(`${this.authUrl}/profile`, profileData, { withCredentials: true }).pipe(
      tap((response: any) => {
        // Update stored user data with new profile information
        const currentUser = this.getCurrentUser();
        if (currentUser && response.user) {
          this.storeUser(response.user);
        }
      })
    );
  }

  // Google Authentication Methods
  async signInWithGoogle(): Promise<any> {
    try {
      const firebaseResult = await this.firebaseAuthService.signInWithGoogle();

      // Extract user information from Firebase
      const { user, accessToken } = firebaseResult;

      // Send the Firebase ID token to your backend for verification and registration/login
      const backendResponse = await lastValueFrom(
        this.http.post(`${this.authUrl}/google-auth`, {
          firebase_token: accessToken,
          user_data: {
            uid: user.uid,
            email: user.email,
            display_name: user.displayName,
            photo_url: user.photoURL,
            email_verified: user.emailVerified
          }
        }, { withCredentials: true })
      );

      // Store user data (tokens are in HttpOnly cookies)
      if (backendResponse && (backendResponse as any).user) {
        this.storeUser((backendResponse as any).user);
        return backendResponse;
      }

      throw new Error('Invalid response from backend');
    } catch (error) {
      console.error('Google sign-in error:', error);
      throw error;
    }
  }

  private storeUser(user: any): void {
    localStorage.setItem(this.userKey, JSON.stringify(user));
    this.currentUserSource.next(user);
    this.isLoggedInSource.next(true);
  }

  private clearAuthData(): void {
    // Only clear user data from localStorage (tokens are in HttpOnly cookies)
    localStorage.removeItem(this.userKey);
    this.currentUserSource.next(null);
    this.isLoggedInSource.next(false);
  }

  // BYOK: Gemini API key management

  setApiKey(apiKey: string): Observable<any> {
    return this.http.post(`${this.authUrl}/api-key`, { api_key: apiKey }, { withCredentials: true }).pipe(
      tap((response: any) => {
        if (response?.user) {
          this.storeUser(response.user);
        }
      })
    );
  }

  deleteApiKey(): Observable<any> {
    return this.http.delete(`${this.authUrl}/api-key`, { withCredentials: true }).pipe(
      tap((response: any) => {
        if (response?.user) {
          this.storeUser(response.user);
        }
      })
    );
  }

  hasApiKey(): boolean {
    return !!this.getCurrentUser()?.has_api_key;
  }

  // Role-based methods for learner functionality

  /**
   * Get user's role (creator, learner, or both)
   */
  getUserRole(): string {
    const user = this.getCurrentUser();
    return user?.role || 'both';
  }

  /**
   * Check if user is a creator
   */
  isCreator(): boolean {
    const role = this.getUserRole();
    return role === 'creator' || role === 'both';
  }

  /**
   * Check if user is a learner
   */
  isLearner(): boolean {
    const role = this.getUserRole();
    return role === 'learner' || role === 'both';
  }

  /**
   * Check if user is admin
   */
  isAdmin(): boolean {
    const user = this.getCurrentUser();
    return user?.is_admin === true;
  }
}
