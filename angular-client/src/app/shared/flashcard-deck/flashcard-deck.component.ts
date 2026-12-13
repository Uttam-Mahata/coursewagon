import { CommonModule } from '@angular/common';
import { Component, HostListener, Input, OnChanges, OnInit, SimpleChanges } from '@angular/core';
import { FontAwesomeModule } from '@fortawesome/angular-fontawesome';
import {
  faCheckCircle,
  faChevronLeft,
  faChevronRight,
  faClock,
  faLayerGroup,
  faLightbulb,
  faMagicWandSparkles,
  faRedo,
  faSpinner,
  faSyncAlt
} from '@fortawesome/free-solid-svg-icons';
import {
  FlashcardDeckResponse,
  FlashcardItem,
  FlashcardService,
  Sm2Quality,
  Sm2ReviewResponse
} from '../../services/flashcard.service';

interface RatingOption {
  quality: Sm2Quality;
  label: string;
  sublabel: string;
  buttonClass: string;
}

@Component({
  selector: 'app-flashcard-deck',
  standalone: true,
  imports: [CommonModule, FontAwesomeModule],
  styles: [
    `
      .flashcard-scene {
        perspective: 1200px;
      }

      .flashcard-inner {
        position: relative;
        width: 100%;
        min-height: 15rem;
        transition: transform 0.5s cubic-bezier(0.22, 1, 0.36, 1);
        transform-style: preserve-3d;
      }

      .flashcard-inner.is-flipped {
        transform: rotateY(180deg);
      }

      .flashcard-face {
        backface-visibility: hidden;
        -webkit-backface-visibility: hidden;
      }

      .flashcard-back {
        transform: rotateY(180deg);
      }
    `
  ],
  template: `
    <section
      aria-label="Flashcards and Spaced Repetition"
      class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800/80 sm:p-6"
    >
      <!-- Header -->
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4 dark:border-slate-700/80">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-accent/10 text-accent-ink dark:bg-accent/20">
            <fa-icon [icon]="faLayerGroup" class="text-lg"></fa-icon>
          </div>
          <div>
            <h3 class="text-base font-bold text-slate-900 dark:text-slate-100">
              Flashcards (SM-2)
            </h3>
            <p class="text-xs text-slate-500 dark:text-slate-400">
              Click a card or press <kbd class="rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] dark:border-slate-600 dark:bg-slate-700">Space</kbd> to flip, then rate your recall.
            </p>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          @if (cards.length > 0 && !isLoading) {
            <span
              class="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold"
              [ngClass]="
                dueCount > 0
                  ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300'
                  : 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
              "
            >
              <fa-icon [icon]="dueCount > 0 ? faClock : faCheckCircle" class="text-[11px]"></fa-icon>
              {{ dueCount > 0 ? dueCount + ' Due' : 'All Caught Up' }}
            </span>

            <button
              type="button"
              (click)="generateDeck(true)"
              [disabled]="isGenerating || isReviewing"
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
            (click)="loadDeck()"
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
            {{ isGenerating ? 'Extracting key flashcards from this topic...' : 'Loading flashcards...' }}
          </p>
        </div>
      }

      <!-- Empty State -->
      @if (!isLoading && !isGenerating && cards.length === 0) {
        <div class="flex flex-col items-center justify-center py-10 text-center">
          <div class="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/10 text-accent-ink dark:bg-accent/20">
            <fa-icon [icon]="faLayerGroup" class="text-xl"></fa-icon>
          </div>
          <h4 class="text-sm font-semibold text-slate-800 dark:text-slate-100">
            No flashcards yet
          </h4>
          <p class="mt-1 max-w-md text-xs text-slate-500 dark:text-slate-400">
            Generate spaced-repetition flashcards to lock in key concepts and definitions using the SM-2 algorithm.
          </p>
          <button
            type="button"
            (click)="generateDeck(false)"
            [disabled]="!topicId"
            class="mt-4 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-accent to-accent-strong px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <fa-icon [icon]="faMagicWandSparkles"></fa-icon>
            Generate Flashcards
          </button>
        </div>
      }

      <!-- Active Deck -->
      @if (!isLoading && !isGenerating && cards.length > 0) {
        @if (sessionComplete) {
          <div class="mt-5 flex flex-col items-center rounded-2xl border border-emerald-200 bg-emerald-50/70 px-6 py-8 text-center dark:border-emerald-800/60 dark:bg-emerald-950/30">
            <fa-icon [icon]="faCheckCircle" class="mb-3 text-3xl text-emerald-600 dark:text-emerald-400"></fa-icon>
            <h4 class="text-base font-bold text-slate-900 dark:text-slate-100">
              Review Session Complete!
            </h4>
            <p class="mt-1 text-xs text-slate-600 dark:text-slate-300">
              You reviewed {{ reviewedCount }} {{ reviewedCount === 1 ? 'card' : 'cards' }} in this session.
            </p>
            @if (lastReviewFeedback) {
              <p class="mt-2 rounded-full bg-white/80 px-3 py-1 text-xs font-medium text-emerald-800 dark:bg-slate-800 dark:text-emerald-300">
                {{ lastReviewFeedback }}
              </p>
            }
            <div class="mt-5 flex flex-wrap items-center justify-center gap-2">
              <button
                type="button"
                (click)="restartSession()"
                class="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <fa-icon [icon]="faRedo"></fa-icon>
                Study Again
              </button>
              <button
                type="button"
                (click)="generateDeck(true)"
                class="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-xs font-semibold text-white transition hover:bg-accent-strong"
              >
                <fa-icon [icon]="faMagicWandSparkles"></fa-icon>
                Regenerate Deck
              </button>
            </div>
          </div>
        } @else if (currentCard; as card) {
          <!-- Progress Bar & Navigation Meta -->
          <div class="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div class="flex items-center gap-2">
              <span class="font-semibold text-slate-700 dark:text-slate-200">
                Card {{ currentIndex + 1 }} of {{ cards.length }}
              </span>
              @if (isCardDue(card)) {
                <span class="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800 dark:bg-amber-900/50 dark:text-amber-300">
                  Due
                </span>
              } @else if (card.interval_days && card.interval_days > 0) {
                <span class="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300">
                  Interval: {{ formatInterval(card.interval_days) }}
                </span>
              }
            </div>

            <div class="flex items-center gap-1.5">
              <button
                type="button"
                (click)="previousCard()"
                [disabled]="currentIndex === 0"
                aria-label="Previous flashcard"
                class="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-slate-700 dark:bg-slate-900/60 dark:text-slate-300 dark:hover:bg-slate-700"
              >
                <fa-icon [icon]="faChevronLeft" class="text-xs"></fa-icon>
              </button>
              <button
                type="button"
                (click)="nextCard()"
                [disabled]="currentIndex >= cards.length - 1"
                aria-label="Next flashcard"
                class="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-slate-700 dark:bg-slate-900/60 dark:text-slate-300 dark:hover:bg-slate-700"
              >
                <fa-icon [icon]="faChevronRight" class="text-xs"></fa-icon>
              </button>
            </div>
          </div>

          <div class="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
            <div
              class="h-full rounded-full bg-accent transition-all duration-300"
              [style.width.%]="progressPercent"
            ></div>
          </div>

          <!-- Flip Card -->
          <div class="flashcard-scene mt-4">
            <div
              role="button"
              tabindex="0"
              (click)="toggleFlip()"
              (keydown.enter)="toggleFlip()"
              [attr.aria-pressed]="isFlipped"
              aria-label="Flip flashcard"
              class="flashcard-inner cursor-pointer select-none"
              [class.is-flipped]="isFlipped"
            >
              <!-- Front Face -->
              <div
                class="flashcard-face absolute inset-0 flex flex-col justify-between rounded-2xl border-2 border-slate-200 bg-gradient-to-br from-white to-slate-50 p-6 shadow-sm transition hover:border-accent/40 dark:border-slate-700 dark:from-slate-800 dark:to-slate-900/90 dark:hover:border-accent-light/40"
              >
                <div class="flex items-center justify-between gap-2">
                  <span class="rounded-md bg-accent/10 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-accent-ink dark:bg-accent/25">
                    Front
                  </span>
                  @if (card.hint) {
                    <button
                      type="button"
                      (click)="toggleHint($event)"
                      class="inline-flex items-center gap-1 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800 hover:bg-amber-100 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-300"
                    >
                      <fa-icon [icon]="faLightbulb"></fa-icon>
                      {{ showHint ? 'Hide Hint' : 'Hint' }}
                    </button>
                  }
                </div>

                <div class="my-4 flex flex-1 flex-col items-center justify-center text-center">
                  <p class="text-base font-semibold leading-relaxed text-slate-900 dark:text-slate-100 sm:text-lg">
                    {{ card.front }}
                  </p>
                  @if (showHint && card.hint) {
                    <p class="mt-3 rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                      <span class="font-semibold">Hint:</span> {{ card.hint }}
                    </p>
                  }
                </div>

                <div class="flex items-center justify-center gap-1.5 text-xs text-slate-400 dark:text-slate-500">
                  <fa-icon [icon]="faSyncAlt" class="text-[11px]"></fa-icon>
                  Click or press Space to reveal answer
                </div>
              </div>

              <!-- Back Face -->
              <div
                class="flashcard-face flashcard-back absolute inset-0 flex flex-col justify-between rounded-2xl border-2 border-accent/40 bg-gradient-to-br from-slate-50 to-white p-6 shadow-sm dark:border-accent-light/40 dark:from-slate-900 dark:to-slate-800"
              >
                <div class="flex items-center justify-between gap-2">
                  <span class="rounded-md bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300">
                    Answer
                  </span>
                  <span class="text-[11px] text-slate-400 dark:text-slate-500">
                    Click to flip back
                  </span>
                </div>

                <div class="my-4 flex flex-1 items-center justify-center text-center">
                  <p class="text-sm leading-relaxed text-slate-800 dark:text-slate-100 sm:text-base">
                    {{ card.back }}
                  </p>
                </div>

                <div class="text-center text-xs text-slate-400 dark:text-slate-500">
                  Rate how well you recalled this card below
                </div>
              </div>
            </div>
          </div>

          <!-- Last Review Interval Feedback -->
          @if (lastReviewFeedback) {
            <div class="mt-3 text-center text-xs font-medium text-emerald-700 dark:text-emerald-400">
              {{ lastReviewFeedback }}
            </div>
          }

          <!-- SM-2 Rating Controls -->
          <div class="mt-4">
            @if (!isFlipped) {
              <button
                type="button"
                (click)="toggleFlip()"
                class="w-full rounded-xl border border-slate-200 bg-slate-50 py-2.5 text-sm font-semibold text-slate-700 transition hover:border-accent/40 hover:text-accent-ink dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-200 dark:hover:border-accent-light/40 dark:hover:text-accent-light"
              >
                Show Answer
              </button>
            } @else {
              <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
                @for (option of ratingOptions; track option.quality) {
                  <button
                    type="button"
                    (click)="rateCard(option.quality)"
                    [disabled]="isReviewing"
                    class="flex flex-col items-center justify-center rounded-xl border px-3 py-2.5 text-center transition disabled:cursor-not-allowed disabled:opacity-50"
                    [ngClass]="option.buttonClass"
                  >
                    <span class="text-xs font-bold">{{ option.label }}</span>
                    <span class="mt-0.5 text-[11px] opacity-80">
                      {{ previewInterval(card, option.quality) }}
                    </span>
                  </button>
                }
              </div>
            }
          </div>
        }
      }
    </section>
  `
})
export class FlashcardDeckComponent implements OnInit, OnChanges {
  @Input() topicId!: number;

  // Icons
  readonly faLayerGroup = faLayerGroup;
  readonly faMagicWandSparkles = faMagicWandSparkles;
  readonly faSpinner = faSpinner;
  readonly faChevronLeft = faChevronLeft;
  readonly faChevronRight = faChevronRight;
  readonly faLightbulb = faLightbulb;
  readonly faSyncAlt = faSyncAlt;
  readonly faClock = faClock;
  readonly faCheckCircle = faCheckCircle;
  readonly faRedo = faRedo;

  readonly ratingOptions: RatingOption[] = [
    {
      quality: 1,
      label: 'Again (1)',
      sublabel: 'Reset',
      buttonClass:
        'border-red-200 bg-red-50 text-red-800 hover:bg-red-100 dark:border-red-800/60 dark:bg-red-950/40 dark:text-red-300 dark:hover:bg-red-900/50'
    },
    {
      quality: 3,
      label: 'Hard (3)',
      sublabel: 'Short',
      buttonClass:
        'border-amber-200 bg-amber-50 text-amber-800 hover:bg-amber-100 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-300 dark:hover:bg-amber-900/50'
    },
    {
      quality: 4,
      label: 'Good (4)',
      sublabel: 'Normal',
      buttonClass:
        'border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800/60 dark:bg-emerald-950/40 dark:text-emerald-300 dark:hover:bg-emerald-900/50'
    },
    {
      quality: 5,
      label: 'Easy (5)',
      sublabel: 'Longer',
      buttonClass:
        'border-sky-200 bg-sky-50 text-sky-800 hover:bg-sky-100 dark:border-sky-800/60 dark:bg-sky-950/40 dark:text-sky-300 dark:hover:bg-sky-900/50'
    }
  ];

  cards: FlashcardItem[] = [];
  dueCount = 0;
  currentIndex = 0;
  isFlipped = false;
  showHint = false;
  sessionComplete = false;
  reviewedCount = 0;
  lastReviewFeedback = '';

  isLoading = false;
  isGenerating = false;
  isReviewing = false;
  errorMessage = '';

  constructor(private flashcardService: FlashcardService) {}

  ngOnInit(): void {
    if (this.topicId) {
      this.loadDeck();
    }
  }

  ngOnChanges(changes: SimpleChanges): void {
    const topicChange = changes['topicId'];
    if (topicChange && !topicChange.firstChange && this.topicId) {
      this.resetState();
      this.loadDeck();
    }
  }

  @HostListener('window:keydown', ['$event'])
  onKeyDown(event: KeyboardEvent): void {
    if (event.code !== 'Space' && event.key !== ' ') {
      return;
    }
    if (this.cards.length === 0 || this.sessionComplete || this.isLoading || this.isGenerating) {
      return;
    }

    const target = event.target as HTMLElement | null;
    if (
      target &&
      (target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.tagName === 'SELECT' ||
        target.isContentEditable)
    ) {
      return;
    }

    event.preventDefault();
    this.toggleFlip();
  }

  get currentCard(): FlashcardItem | null {
    return this.cards[this.currentIndex] ?? null;
  }

  get progressPercent(): number {
    if (this.cards.length === 0) {
      return 0;
    }
    return Math.round(((this.currentIndex + 1) / this.cards.length) * 100);
  }

  loadDeck(): void {
    if (!this.topicId) {
      return;
    }
    this.isLoading = true;
    this.errorMessage = '';

    this.flashcardService.getFlashcards(this.topicId).subscribe({
      next: (res: FlashcardDeckResponse) => {
        this.applyDeckResponse(res);
        this.isLoading = false;
      },
      error: (err) => {
        this.isLoading = false;
        if (err?.status === 404) {
          this.cards = [];
          this.dueCount = 0;
          return;
        }
        this.errorMessage = err?.error?.detail || 'Failed to load flashcards.';
      }
    });
  }

  generateDeck(forceRegenerate: boolean): void {
    if (!this.topicId) {
      return;
    }
    this.isGenerating = true;
    this.errorMessage = '';
    this.lastReviewFeedback = '';
    this.sessionComplete = false;
    this.reviewedCount = 0;

    this.flashcardService.generateFlashcards(this.topicId, forceRegenerate).subscribe({
      next: (res: FlashcardDeckResponse) => {
        this.applyDeckResponse(res);
        this.isGenerating = false;
      },
      error: (err) => {
        this.isGenerating = false;
        this.errorMessage = err?.error?.detail || 'Failed to generate flashcards. Please try again.';
      }
    });
  }

  toggleFlip(): void {
    this.isFlipped = !this.isFlipped;
  }

  toggleHint(event: Event): void {
    event.stopPropagation();
    this.showHint = !this.showHint;
  }

  previousCard(): void {
    if (this.currentIndex > 0) {
      this.currentIndex--;
      this.isFlipped = false;
      this.showHint = false;
    }
  }

  nextCard(): void {
    if (this.currentIndex < this.cards.length - 1) {
      this.currentIndex++;
      this.isFlipped = false;
      this.showHint = false;
    }
  }

  rateCard(quality: Sm2Quality): void {
    const card = this.currentCard;
    if (!card || this.isReviewing) {
      return;
    }

    this.isReviewing = true;
    this.errorMessage = '';

    this.flashcardService.reviewFlashcard(card.id, quality).subscribe({
      next: (res: Sm2ReviewResponse) => {
        const wasDue = this.isCardDue(card);
        card.ease_factor = res.ease_factor;
        card.interval_days = res.interval_days;
        card.repetitions = res.repetitions;
        card.next_review_at = res.next_review_at;
        card.last_reviewed_at = res.last_reviewed_at ?? new Date().toISOString();
        card.is_due = quality < 3;

        if (wasDue && !card.is_due && this.dueCount > 0) {
          this.dueCount--;
        }

        this.reviewedCount++;
        this.lastReviewFeedback = `Scheduled next review in ${this.formatInterval(res.interval_days)}.`;
        this.isReviewing = false;
        this.isFlipped = false;
        this.showHint = false;

        if (this.currentIndex < this.cards.length - 1) {
          this.currentIndex++;
        } else {
          this.sessionComplete = true;
        }
      },
      error: (err) => {
        this.isReviewing = false;
        this.errorMessage = err?.error?.detail || 'Failed to save flashcard review.';
      }
    });
  }

  restartSession(): void {
    this.currentIndex = 0;
    this.isFlipped = false;
    this.showHint = false;
    this.sessionComplete = false;
    this.reviewedCount = 0;
    this.lastReviewFeedback = '';
  }

  isCardDue(card: FlashcardItem): boolean {
    if (typeof card.is_due === 'boolean') {
      return card.is_due;
    }
    if (!card.next_review_at) {
      return true;
    }
    const nextDate = new Date(card.next_review_at).getTime();
    return Number.isNaN(nextDate) || nextDate <= Date.now();
  }

  previewInterval(card: FlashcardItem, quality: Sm2Quality): string {
    if (quality < 3) {
      return '1 day';
    }
    const reps = card.repetitions ?? 0;
    const prevInterval = card.interval_days ?? 0;
    const ef = card.ease_factor ?? 2.5;
    const nextEf = Math.max(
      1.3,
      ef + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    );

    let days: number;
    if (reps === 0) {
      days = 1;
    } else if (reps === 1) {
      days = 6;
    } else {
      days = Math.max(1, Math.round(prevInterval * nextEf));
    }

    return this.formatInterval(days);
  }

  formatInterval(days: number): string {
    if (days <= 1) {
      return '1 day';
    }
    if (days < 30) {
      return `${days} days`;
    }
    const months = Math.round(days / 30);
    return months === 1 ? '1 month' : `${months} months`;
  }

  private applyDeckResponse(res: FlashcardDeckResponse): void {
    const incoming = Array.isArray(res?.cards)
      ? res.cards
      : Array.isArray(res?.flashcards)
        ? res.flashcards
        : [];
    this.cards = incoming;
    this.dueCount =
      typeof res?.due_count === 'number'
        ? res.due_count
        : incoming.filter((c) => this.isCardDue(c)).length;
    this.currentIndex = 0;
    this.isFlipped = false;
    this.showHint = false;
    this.sessionComplete = false;
  }

  private resetState(): void {
    this.cards = [];
    this.dueCount = 0;
    this.currentIndex = 0;
    this.isFlipped = false;
    this.showHint = false;
    this.sessionComplete = false;
    this.reviewedCount = 0;
    this.lastReviewFeedback = '';
    this.errorMessage = '';
  }
}
