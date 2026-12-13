import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import {
  QuizService,
  TopicQuizResponse,
  QuizSubmitResult
} from './quiz.service';
import { environment } from '../../environments/environment';

describe('QuizService', () => {
  let service: QuizService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        QuizService
      ]
    });
    service = TestBed.inject(QuizService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });

  it('should fetch topic quiz with credentials', () => {
    const mockResponse: TopicQuizResponse = {
      topic_id: 42,
      questions: [
        {
          id: 'q1',
          type: 'mcq',
          question: 'What is 2 + 2?',
          options: ['3', '4', '5'],
          hint: 'Even number'
        }
      ],
      latest_attempt: null
    };

    service.getQuiz(42).subscribe((res) => {
      expect(res).toEqual(mockResponse);
    });

    const req = httpMock.expectOne(`${environment.apiUrl}/topics/42/quiz`);
    expect(req.request.method).toBe('GET');
    expect(req.request.withCredentials).toBeTrue();
    req.flush(mockResponse);
  });

  it('should generate topic quiz with credentials', () => {
    const mockResponse: TopicQuizResponse = {
      topic_id: 42,
      questions: [
        {
          id: 'q1',
          type: 'short_answer',
          question: 'Define HTTP.'
        }
      ]
    };

    service.generateQuiz(42, true).subscribe((res) => {
      expect(res.questions.length).toBe(1);
    });

    const req = httpMock.expectOne(`${environment.apiUrl}/topics/42/quiz/generate`);
    expect(req.request.method).toBe('POST');
    expect(req.request.withCredentials).toBeTrue();
    expect(req.request.body).toEqual({ force_regenerate: true });
    req.flush(mockResponse);
  });

  it('should submit quiz answers with credentials', () => {
    const mockResult: QuizSubmitResult = {
      score: 100,
      correct_count: 1,
      total_count: 1,
      passed: true,
      results: [
        {
          question_id: 'q1',
          correct: true,
          correct_answer: '4',
          explanation: '2 + 2 equals 4.'
        }
      ]
    };

    service.submitQuiz(42, [{ question_id: 'q1', answer: '4' }]).subscribe((res) => {
      expect(res).toEqual(mockResult);
    });

    const req = httpMock.expectOne(`${environment.apiUrl}/topics/42/quiz/submit`);
    expect(req.request.method).toBe('POST');
    expect(req.request.withCredentials).toBeTrue();
    expect(req.request.body).toEqual({
      answers: [{ question_id: 'q1', answer: '4' }]
    });
    req.flush(mockResult);
  });
});
