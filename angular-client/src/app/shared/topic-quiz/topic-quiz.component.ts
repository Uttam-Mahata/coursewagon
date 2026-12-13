import { CommonModule } from '@angular/common';
import { Component, Input, OnChanges, OnInit, SimpleChanges } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { FontAwesomeModule } from '@fortawesome/angular-fontawesome';
import {
  faCheckCircle,
  faCircleQuestion,
  faLightbulb,
  faMagicWandSparkles,
  faRedo,
  faSpinner,
  faTimesCircle,
  faTrophy
} from '@fortawesome/free-solid-svg-icons';
import {
  QuizAnswerSubmission,
  QuizAttemptSummary,
  QuizQuestion,
  QuizQuestionResult,
  QuizService,
  QuizSubmitResult,
  TopicQuizResponse
} from '../../services/quiz.service';

@Component({
  selector: 'app-topic-quiz',
  standalone: true,
  imports: [CommonModule, FormsModule, FontAwesomeModule],
  template: `
    <section
      aria-label="Practice Quiz"
      class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800/80 sm:p-6"
    >
      <!-- Header -->
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4 dark:border-slate-700/80">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-accent/10 text-accent-ink dark:bg-accent/20">
            <fa-icon [icon]="faCircleQuestion" class="text-lg"></fa-icon>
          </div>
          <div>
            <h3 class="text-base font-bold text-slate-900 dark:text-slate-100">
              Practice Quiz
            </h3>
            <p class="text-xs text-slate-500 dark:text-slate-400">
              Test your understanding with instant feedback and explanations.
            </p>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          @if (latestAttempt && !submitResult) {
            <span
              class="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold"
              [ngClass]="
                latestAttempt.score >= 70
                  ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
                  : 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300'
              "
            >
              <fa-icon [icon]="faTrophy" class="text-[11px]"></fa-icon>
              Last score: {{ latestAttempt.score | number: '1.0-0' }}%
            </span>
          }

          @if (questions.length > 0 && !isLoading) {
            <button
              type="button"
              (click)="generateQuiz(true)"
              [disabled]="isGenerating || isSubmitting"
              class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-accent/40 hover:text-accent-ink disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-600 dark:bg-slate-700/60 dark:text-slate-200 dark:hover:border-accent-light/50 dark:hover:text-accent-light"
            >
              <fa-icon [icon]="isGenerating ? faSpinner : faMagicWandSparkles" [animation]="isGenerating ? 'spin' : undefined"></fa-icon>
              {{ isGenerating ? 'Regenerating...' : 'Regenerate' }}
            </button>
          }
        </div>
      </div>

      <!-- Error Banner -->
      @if (errorMessage) {
        <div
          role="alert"
          class="mt-4 flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800/60 dark:bg-red-950/40 dark:text-red-300"
        >
          <span>{{ errorMessage }}</span>
          <button
            type="button"
            (click)="loadQuiz()"
            class="shrink-0 rounded-lg bg-red-100 px-2.5 py-1 text-xs font-semibold text-red-800 hover:bg-red-200 dark:bg-red-900/50 dark:text-red-200"
          >
            Retry
          </button>
        </div>
      }

      <!-- Loading State -->
      @if (isLoading || isGenerating) {
        <div class="flex flex-col items-center justify-center py-10 text-center">
          <fa-icon [icon]="faSpinner" animation="spin" class="mb-3 text-2xl text-accent-ink"></fa-icon>
          <p class="text-sm font-medium text-slate-700 dark:text-slate-200">
            {{ isGenerating ? 'Generating practice questions from this topic...' : 'Loading practice quiz...' }}
          </p>
        </div>
      }

      <!-- Empty State -->
      @if (!isLoading && !isGenerating && questions.length === 0) {
        <div class="flex flex-col items-center justify-center py-10 text-center">
          <div class="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/10 text-accent-ink dark:bg-accent/20">
            <fa-icon [icon]="faMagicWandSparkles" class="text-xl"></fa-icon>
          </div>
          <h4 class="text-sm font-semibold text-slate-800 dark:text-slate-100">
            No practice quiz yet
          </h4>
          <p class="mt-1 max-w-md text-xs text-slate-500 dark:text-slate-400">
            Generate a tailored set of multiple-choice and short-answer questions directly from this topic's content.
          </p>
          <button
            type="button"
            (click)="generateQuiz(false)"
            [disabled]="!topicId"
            class="mt-4 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-accent to-accent-strong px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <fa-icon [icon]="faMagicWandSparkles"></fa-icon>
            Generate Practice Quiz
          </button>
        </div>
      }

      <!-- Score / Mastery Summary Banner -->
      @if (submitResult && !isLoading && !isGenerating) {
        <div
          class="mt-5 rounded-xl border p-4"
          [ngClass]="
            submitResult.passed || submitResult.score >= 70
              ? 'border-emerald-200 bg-emerald-50/80 dark:border-emerald-800/60 dark:bg-emerald-950/30'
              : 'border-amber-200 bg-amber-50/80 dark:border-amber-800/60 dark:bg-amber-950/30'
          "
        >
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="flex items-center gap-2.5">
              <fa-icon
                [icon]="submitResult.passed || submitResult.score >= 70 ? faTrophy : faCircleQuestion"
                class="text-lg"
                [ngClass]="
                  submitResult.passed || submitResult.score >= 70
                    ? 'text-emerald-600 dark:text-emerald-400'
                    : 'text-amber-600 dark:text-amber-400'
                "
              ></fa-icon>
              <div>
                <div class="flex items-center gap-2">
                  <span class="text-base font-bold text-slate-900 dark:text-slate-100">
                    Score: {{ submitResult.score | number: '1.0-0' }}%
                  </span>
                  <span
                    class="rounded-full px-2.5 py-0.5 text-xs font-semibold"
                    [ngClass]="
                      submitResult.passed || submitResult.score >= 70
                        ? 'bg-emerald-200/80 text-emerald-900 dark:bg-emerald-900/60 dark:text-emerald-200'
                        : 'bg-amber-200/80 text-amber-900 dark:bg-amber-900/60 dark:text-amber-200'
                    "
                  >
                    {{ submitResult.passed || submitResult.score >= 70 ? 'Mastered' : 'Keep Practicing' }}
                  </span>
                </div>
                <p class="text-xs text-slate-600 dark:text-slate-300">
                  {{ submitResult.correct_count }} of {{ submitResult.total_count }} questions answered correctly.
                </p>
              </div>
            </div>

            <div class="flex items-center gap-2">
              <button
                type="button"
                (click)="retakeQuiz()"
                class="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <fa-icon [icon]="faRedo"></fa-icon>
                Retake
              </button>
              <button
                type="button"
                (click)="generateQuiz(true)"
                class="inline-flex items-center gap-1.5 rounded-xl bg-accent px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-accent-strong"
              >
                <fa-icon [icon]="faMagicWandSparkles"></fa-icon>
                Regenerate
              </button>
            </div>
          </div>

          <!-- Mastery Progress Bar -->
          <div class="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
            <div
              class="h-full rounded-full transition-all duration-500"
              [style.width.%]="clampPercent(submitResult.score)"
              [ngClass]="
                submitResult.score >= 70
                  ? 'bg-brand-emerald'
                  : submitResult.score >= 40
                    ? 'bg-amber-500'
                    : 'bg-red-500'
              "
            ></div>
          </div>
        </div>
      }

      <!-- Questions List -->
      @if (!isLoading && !isGenerating && questions.length > 0) {
        <div class="mt-5 space-y-4">
          @for (question of questions; track question.id; let idx = $index) {
            <div
              class="rounded-xl border p-4 transition"
              [ngClass]="getQuestionCardClass(question.id)"
            >
              <!-- Question Header -->
              <div class="flex flex-wrap items-start justify-between gap-2">
                <div class="flex items-start gap-2.5">
                  <span
                    class="mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-bold text-slate-700 dark:bg-slate-700 dark:text-slate-200"
                  >
                    {{ idx + 1 }}
                  </span>
                  <div>
                    <span class="mb-1 inline-block rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-700/80 dark:text-slate-300">
                      {{ question.type === 'mcq' ? 'Multiple Choice' : 'Short Answer' }}
                    </span>
                    <p class="text-sm font-semibold leading-relaxed text-slate-900 dark:text-slate-100">
                      {{ question.question }}
                    </p>
                  </div>
                </div>

                <div class="flex shrink-0 items-center gap-2">
                  @if (getResult(question.id); as res) {
                    <span
                      class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold"
                      [ngClass]="
                        res.correct
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300'
                          : 'bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-300'
                      "
                    >
                      <fa-icon [icon]="res.correct ? faCheckCircle : faTimesCircle"></fa-icon>
                      {{ res.correct ? 'Correct' : 'Incorrect' }}
                    </span>
                  }

                  @if (question.hint) {
                    <button
                      type="button"
                      (click)="toggleHint(question.id)"
                      [attr.aria-expanded]="isHintVisible(question.id)"
                      class="inline-flex items-center gap-1 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800 transition hover:bg-amber-100 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-300 dark:hover:bg-amber-900/40"
                    >
                      <fa-icon [icon]="faLightbulb"></fa-icon>
                      {{ isHintVisible(question.id) ? 'Hide Hint' : 'Hint' }}
                    </button>
                  }
                </div>
              </div>

              <!-- Toggleable Hint -->
              @if (question.hint && isHintVisible(question.id)) {
                <div class="mt-3 rounded-lg border border-amber-200/80 bg-amber-50/70 px-3 py-2 text-xs text-amber-900 dark:border-amber-800/50 dark:bg-amber-950/30 dark:text-amber-200">
                  <span class="font-semibold">Hint:</span> {{ question.hint }}
                </div>
              }

              <!-- MCQ Options -->
              @if (question.type === 'mcq' && question.options && question.options.length > 0) {
                <div class="mt-3 space-y-2">
                  @for (option of question.options; track option; let optIdx = $index) {
                    <button
                      type="button"
                      (click)="selectAnswer(question.id, option)"
                      [disabled]="submitResult !== null"
                      class="flex w-full items-center gap-3 rounded-xl border px-3.5 py-2.5 text-left text-sm transition disabled:cursor-default"
                      [ngClass]="getOptionClass(question.id, option)"
                    >
                      <span
                        class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-bold"
                        [ngClass]="getOptionBadgeClass(question.id, option)"
                      >
                        {{ getOptionLetter(optIdx) }}
                      </span>
                      <span class="flex-1 leading-snug">{{ option }}</span>
                    </button>
                  }
                </div>
              }

              <!-- Short Answer Input -->
              @if (question.type === 'short_answer' || !question.options || question.options.length === 0) {
                <div class="mt-3">
                  <textarea
                    rows="2"
                    [ngModel]="getAnswer(question.id)"
                    (ngModelChange)="selectAnswer(question.id, $event)"
                    [disabled]="submitResult !== null"
                    placeholder="Type your answer here..."
                    class="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 transition focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20 disabled:bg-slate-100 disabled:text-slate-600 dark:border-slate-600 dark:bg-slate-900/70 dark:text-slate-100 dark:placeholder-slate-500 dark:disabled:bg-slate-800/60 dark:disabled:text-slate-400"
                  ></textarea>
                </div>
              }

              <!-- Per-Question Feedback & Explanation -->
              @if (getResult(question.id); as res) {
                <div class="mt-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-700 dark:bg-slate-900/60">
                  @if (!res.correct && res.correct_answer) {
                    <p class="mb-1 text-slate-800 dark:text-slate-200">
                      <span class="font-semibold text-emerald-700 dark:text-emerald-400">Correct Answer:</span>
                      {{ res.correct_answer }}
                    </p>
                  }
                  @if (res.explanation || question.explanation) {
                    <p class="leading-relaxed text-slate-600 dark:text-slate-300">
                      <span class="font-semibold text-slate-800 dark:text-slate-100">Explanation:</span>
                      {{ res.explanation || question.explanation }}
                    </p>
                  }
                </div>
              }
            </div>
          }
        </div>

        <!-- Footer Submit Controls -->
        @if (!submitResult) {
          <div class="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4 dark:border-slate-700/80">
            <span class="text-xs font-medium text-slate-500 dark:text-slate-400">
              {{ answeredCount }} of {{ questions.length }} answered
            </span>

            <button
              type="button"
              (click)="submitQuiz()"
              [disabled]="isSubmitting || answeredCount === 0"
              class="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-accent to-accent-strong px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
            >
              @if (isSubmitting) {
                <fa-icon [icon]="faSpinner" animation="spin"></fa-icon>
                Grading...
              } @else {
                <fa-icon [icon]="faCheckCircle"></fa-icon>
                Submit Quiz
              }
            </button>
          </div>
        }
      }
    </section>
  `
})
export class TopicQuizComponent implements OnInit, OnChanges {
  @Input() topicId!: number;

  // Icons
  readonly faCircleQuestion = faCircleQuestion;
  readonly faLightbulb = faLightbulb;
  readonly faCheckCircle = faCheckCircle;
  readonly faTimesCircle = faTimesCircle;
  readonly faMagicWandSparkles = faMagicWandSparkles;
  readonly faRedo = faRedo;
  readonly faSpinner = faSpinner;
  readonly faTrophy = faTrophy;

  questions: QuizQuestion[] = [];
  latestAttempt: QuizAttemptSummary | null = null;
  submitResult: QuizSubmitResult | null = null;

  answersMap = new Map<string, string>();
  visibleHints = new Set<string>();
  resultsMap = new Map<string, QuizQuestionResult>();

  isLoading = false;
  isGenerating = false;
  isSubmitting = false;
  errorMessage = '';

  constructor(private quizService: QuizService) {}

  ngOnInit(): void {
    if (this.topicId) {
      this.loadQuiz();
    }
  }

  ngOnChanges(changes: SimpleChanges): void {
    const topicChange = changes['topicId'];
    if (topicChange && !topicChange.firstChange && this.topicId) {
      this.resetState();
      this.loadQuiz();
    }
  }

  get answeredCount(): number {
    let count = 0;
    for (const q of this.questions) {
      const val = this.answersMap.get(String(q.id));
      if (val && val.trim().length > 0) {
        count++;
      }
    }
    return count;
  }

  loadQuiz(): void {
    if (!this.topicId) {
      return;
    }
    this.isLoading = true;
    this.errorMessage = '';

    this.quizService.getQuiz(this.topicId).subscribe({
      next: (res: TopicQuizResponse) => {
        this.applyQuizResponse(res);
        this.isLoading = false;
      },
      error: (err) => {
        this.isLoading = false;
        if (err?.status === 404) {
          this.questions = [];
          this.latestAttempt = null;
          return;
        }
        this.errorMessage = err?.error?.detail || 'Failed to load practice quiz.';
      }
    });
  }

  generateQuiz(forceRegenerate: boolean): void {
    if (!this.topicId) {
      return;
    }
    this.isGenerating = true;
    this.errorMessage = '';
    this.resetAttemptState();

    this.quizService.generateQuiz(this.topicId, forceRegenerate).subscribe({
      next: (res: TopicQuizResponse) => {
        this.applyQuizResponse(res);
        this.isGenerating = false;
      },
      error: (err) => {
        this.isGenerating = false;
        this.errorMessage = err?.error?.detail || 'Failed to generate practice quiz. Please try again.';
      }
    });
  }

  selectAnswer(questionId: string | number, answer: string): void {
    if (this.submitResult) {
      return;
    }
    this.answersMap.set(String(questionId), answer);
  }

  getAnswer(questionId: string | number): string {
    return this.answersMap.get(String(questionId)) ?? '';
  }

  toggleHint(questionId: string | number): void {
    const key = String(questionId);
    if (this.visibleHints.has(key)) {
      this.visibleHints.delete(key);
    } else {
      this.visibleHints.add(key);
    }
  }

  isHintVisible(questionId: string | number): boolean {
    return this.visibleHints.has(String(questionId));
  }

  getResult(questionId: string | number): QuizQuestionResult | undefined {
    return this.resultsMap.get(String(questionId));
  }

  submitQuiz(): void {
    if (!this.topicId || this.questions.length === 0 || this.isSubmitting) {
      return;
    }

    const answers: QuizAnswerSubmission[] = this.questions.map((q) => ({
      question_id: q.id,
      answer: (this.answersMap.get(String(q.id)) ?? '').trim()
    }));

    this.isSubmitting = true;
    this.errorMessage = '';

    this.quizService.submitQuiz(this.topicId, answers).subscribe({
      next: (res: QuizSubmitResult) => {
        this.submitResult = res;
        this.resultsMap.clear();
        for (const item of res.results ?? []) {
          this.resultsMap.set(String(item.question_id), item);
        }
        this.latestAttempt = {
          score: res.score,
          correct_count: res.correct_count,
          total_count: res.total_count,
          passed: res.passed
        };
        this.isSubmitting = false;
      },
      error: (err) => {
        this.isSubmitting = false;
        this.errorMessage = err?.error?.detail || 'Failed to submit quiz answers.';
      }
    });
  }

  retakeQuiz(): void {
    this.resetAttemptState();
  }

  getOptionLetter(index: number): string {
    return String.fromCharCode(65 + index);
  }

  clampPercent(score: number): number {
    return Math.max(0, Math.min(100, Math.round(score)));
  }

  getQuestionCardClass(questionId: string | number): string {
    const res = this.getResult(questionId);
    if (!res) {
      return 'border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800/60';
    }
    return res.correct
      ? 'border-emerald-300 bg-emerald-50/30 dark:border-emerald-800/70 dark:bg-emerald-950/20'
      : 'border-red-300 bg-red-50/30 dark:border-red-800/70 dark:bg-red-950/20';
  }

  getOptionClass(questionId: string | number, option: string): string {
    const selected = this.getAnswer(questionId) === option;
    const res = this.getResult(questionId);

    if (res) {
      const isCorrectOption =
        res.correct_answer.trim().toLowerCase() === option.trim().toLowerCase();
      if (isCorrectOption) {
        return 'border-emerald-400 bg-emerald-50 text-emerald-950 dark:border-emerald-600 dark:bg-emerald-950/50 dark:text-emerald-100';
      }
      if (selected && !res.correct) {
        return 'border-red-400 bg-red-50 text-red-950 dark:border-red-600 dark:bg-red-950/50 dark:text-red-100';
      }
      return 'border-slate-200 bg-white/70 text-slate-500 dark:border-slate-700 dark:bg-slate-900/40 dark:text-slate-400';
    }

    if (selected) {
      return 'border-accent bg-accent/10 text-slate-900 ring-1 ring-accent dark:border-accent-light dark:bg-accent/25 dark:text-white dark:ring-accent-light';
    }

    return 'border-slate-200 bg-white text-slate-700 hover:border-accent/50 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-200 dark:hover:border-accent-light/50 dark:hover:bg-slate-800';
  }

  getOptionBadgeClass(questionId: string | number, option: string): string {
    const selected = this.getAnswer(questionId) === option;
    const res = this.getResult(questionId);

    if (res) {
      const isCorrectOption =
        res.correct_answer.trim().toLowerCase() === option.trim().toLowerCase();
      if (isCorrectOption) {
        return 'border-emerald-500 bg-emerald-500 text-white';
      }
      if (selected && !res.correct) {
        return 'border-red-500 bg-red-500 text-white';
      }
    }

    if (selected) {
      return 'border-accent bg-accent text-white';
    }

    return 'border-slate-300 text-slate-600 dark:border-slate-600 dark:text-slate-300';
  }

  private applyQuizResponse(res: TopicQuizResponse): void {
    this.questions = Array.isArray(res?.questions) ? res.questions : [];
    this.latestAttempt = res?.latest_attempt ?? null;
  }

  private resetAttemptState(): void {
    this.submitResult = null;
    this.answersMap.clear();
    this.resultsMap.clear();
    this.visibleHints.clear();
  }

  private resetState(): void {
    this.questions = [];
    this.latestAttempt = null;
    this.errorMessage = '';
    this.resetAttemptState();
  }
}
