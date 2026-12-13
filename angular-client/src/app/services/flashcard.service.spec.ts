import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import {
  FlashcardService,
  FlashcardDeckResponse,
  Sm2ReviewResponse
} from './flashcard.service';
import { environment } from '../../environments/environment';

describe('FlashcardService', () => {
  let service: FlashcardService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        FlashcardService
      ]
    });
    service = TestBed.inject(FlashcardService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });

  it('should fetch topic flashcards with credentials', () => {
    const mockDeck: FlashcardDeckResponse = {
      topic_id: 7,
      due_count: 1,
      cards: [
        {
          id: 101,
          topic_id: 7,
          front: 'What is SM-2?',
          back: 'A spaced repetition scheduling algorithm.',
          is_due: true
        }
      ]
    };

    service.getFlashcards(7).subscribe((res) => {
      expect(res).toEqual(mockDeck);
    });

    const req = httpMock.expectOne(`${environment.apiUrl}/topics/7/flashcards`);
    expect(req.request.method).toBe('GET');
    expect(req.request.withCredentials).toBeTrue();
    req.flush(mockDeck);
  });

  it('should generate topic flashcards with credentials', () => {
    const mockDeck: FlashcardDeckResponse = {
      topic_id: 7,
      due_count: 2,
      cards: []
    };

    service.generateFlashcards(7, true).subscribe((res) => {
      expect(res).toEqual(mockDeck);
    });

    const req = httpMock.expectOne(`${environment.apiUrl}/topics/7/flashcards/generate`);
    expect(req.request.method).toBe('POST');
    expect(req.request.withCredentials).toBeTrue();
    expect(req.request.body).toEqual({ force_regenerate: true });
    req.flush(mockDeck);
  });

  it('should submit SM-2 flashcard review with credentials', () => {
    const mockReview: Sm2ReviewResponse = {
      flashcard_id: 101,
      ease_factor: 2.6,
      interval_days: 6,
      repetitions: 2,
      next_review_at: '2026-12-19T00:00:00Z'
    };

    service.reviewFlashcard(101, 4).subscribe((res) => {
      expect(res).toEqual(mockReview);
    });

    const req = httpMock.expectOne(`${environment.apiUrl}/topics/flashcards/101/review`);
    expect(req.request.method).toBe('POST');
    expect(req.request.withCredentials).toBeTrue();
    expect(req.request.body).toEqual({ quality: 4 });
    req.flush(mockReview);
  });
});
