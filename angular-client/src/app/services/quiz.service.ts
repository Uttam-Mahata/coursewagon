import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../environments/environment';

export interface QuizQuestion {
  id: string | number;
  type: 'mcq' | 'short_answer';
  question: string;
  options?: string[];
  correct_answer?: string;
  hint?: string;
  explanation?: string;
}

export interface QuizAttemptSummary {
  id?: number;
  score: number;
  correct_count: number;
  total_count: number;
  passed?: boolean;
  created_at?: string;
}

export interface TopicQuizResponse {
  topic_id: number;
  quiz_id?: number;
  questions: QuizQuestion[];
  latest_attempt?: QuizAttemptSummary | null;
  created_at?: string;
  updated_at?: string;
}

export interface QuizAnswerSubmission {
  question_id: string | number;
  answer: string;
}

export interface QuizQuestionResult {
  question_id: string | number;
  correct: boolean;
  correct_answer: string;
  explanation?: string;
  user_answer?: string;
}

export interface QuizSubmitResult {
  attempt_id?: number;
  score: number;
  correct_count: number;
  total_count: number;
  passed: boolean;
  results: QuizQuestionResult[];
}

@Injectable({
  providedIn: 'root'
})
export class QuizService {
  private readonly baseUrl = environment.apiUrl;

  constructor(private http: HttpClient) {}

  getQuiz(topicId: number): Observable<TopicQuizResponse> {
    return this.http.get<TopicQuizResponse>(
      `${this.baseUrl}/topics/${topicId}/quiz`,
      { withCredentials: true }
    );
  }

  generateQuiz(topicId: number, forceRegenerate = false): Observable<TopicQuizResponse> {
    return this.http.post<TopicQuizResponse>(
      `${this.baseUrl}/topics/${topicId}/quiz/generate`,
      { force_regenerate: forceRegenerate },
      { withCredentials: true }
    );
  }

  submitQuiz(topicId: number, answers: QuizAnswerSubmission[]): Observable<QuizSubmitResult> {
    return this.http.post<QuizSubmitResult>(
      `${this.baseUrl}/topics/${topicId}/quiz/submit`,
      { answers },
      { withCredentials: true }
    );
  }
}
