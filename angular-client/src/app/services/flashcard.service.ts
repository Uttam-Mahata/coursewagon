import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../environments/environment';

export type Sm2Quality = 1 | 3 | 4 | 5;

export interface FlashcardItem {
  id: number;
  topic_id: number;
  front: string;
  back: string;
  hint?: string | null;
  ease_factor?: number;
  interval_days?: number;
  repetitions?: number;
  next_review_at?: string | null;
  last_reviewed_at?: string | null;
  is_due?: boolean;
}

export interface FlashcardDeckResponse {
  topic_id: number;
  cards: FlashcardItem[];
  flashcards?: FlashcardItem[];
  total_count?: number;
  due_count: number;
}

export interface Sm2ReviewResponse {
  flashcard_id?: number;
  ease_factor: number;
  interval_days: number;
  repetitions: number;
  next_review_at: string;
  last_reviewed_at?: string;
}

@Injectable({
  providedIn: 'root'
})
export class FlashcardService {
  private readonly baseUrl = environment.apiUrl;

  constructor(private http: HttpClient) {}

  getFlashcards(topicId: number): Observable<FlashcardDeckResponse> {
    return this.http.get<FlashcardDeckResponse>(
      `${this.baseUrl}/topics/${topicId}/flashcards`,
      { withCredentials: true }
    );
  }

  generateFlashcards(topicId: number, forceRegenerate = false): Observable<FlashcardDeckResponse> {
    return this.http.post<FlashcardDeckResponse>(
      `${this.baseUrl}/topics/${topicId}/flashcards/generate`,
      { force_regenerate: forceRegenerate },
      { withCredentials: true }
    );
  }

  reviewFlashcard(flashcardId: number, quality: Sm2Quality): Observable<Sm2ReviewResponse> {
    return this.http.post<Sm2ReviewResponse>(
      `${this.baseUrl}/topics/flashcards/${flashcardId}/review`,
      { quality },
      { withCredentials: true }
    );
  }
}
