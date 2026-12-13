import { AfterViewChecked, Component, ElementRef, OnInit, OnDestroy } from '@angular/core';
import { ActivatedRoute, Router, ParamMap, RouterModule } from '@angular/router';
import { CourseService } from '../services/course.service';
import { SubjectService } from '../services/subject.service';
import { ChapterService } from '../services/chapter.service';
import { TopicService } from '../services/topic.service';
import { ContentService, ExportFormat, GenerationStatus } from '../services/content.service';
import { 
  faHome, faBook, faLayerGroup, faEye, faEyeSlash, faMagic, 
  faInfoCircle, faFileAlt, faSpinner, faChevronRight, faBookOpen,
  faChevronLeft, faList, faDownload, faFilePdf, faCheck
} from '@fortawesome/free-solid-svg-icons';
import { Subscription } from 'rxjs';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { CommonModule } from '@angular/common';
import { FontAwesomeModule } from '@fortawesome/angular-fontawesome';
import { MarkdownModule } from 'ngx-markdown';
import { MathRendererService } from '../services/math-renderer.service';
import { MermaidService } from '../services/mermaid.service';
import { InteractiveContentService } from '../services/interactive-content.service';

@Component({
  selector: 'app-topics-content',
  standalone: true,
  imports: [CommonModule, RouterModule, FontAwesomeModule, MarkdownModule],
  templateUrl: './topics-content.component.html',
  styleUrls: ['./topics-content.component.css']
})
export class TopicsContentComponent implements OnInit, OnDestroy, AfterViewChecked {
  // FontAwesome icons
  faHome = faHome;
  faBook = faBook;
  faLayerGroup = faLayerGroup;
  faEye = faEye;
  faEyeSlash = faEyeSlash;
  faMagic = faMagic;
  faInfoCircle = faInfoCircle;
  faFileAlt = faFileAlt;
  faSpinner = faSpinner;
  faChevronRight = faChevronRight;
  faChevronLeft = faChevronLeft;
  faBookOpen = faBookOpen;
  faList = faList;
  faDownload = faDownload;
  faFilePdf = faFilePdf;
  faCheck = faCheck;

  generationStage: string = 'queued';
  generationLabel: string = '';
  readonly generationSteps = [
    { key: 'outlining', label: 'Outlining' },
    { key: 'writing', label: 'Writing' },
    { key: 'resolving_diagrams', label: 'Resolving Diagrams' }
  ];
  isExportingMarkdown: boolean = false;
  isExportingPdf: boolean = false;
  private pollTimerId: ReturnType<typeof setTimeout> | null = null;
  private needsInteractiveEnhance = false;

  
  content: any = null;
  sanitizedContent: SafeHtml = '';
  courseId: number;
  subjectId: number;
  chapterId: number;
  topicId: number;
  courseName: string = '';
  subjectName: string = '';
  chapterName: string = '';
  topicName: string = '';
  isGenerating: boolean = false;
  errorMessage: string = '';
  currentTopic: any = null; // Track current topic details
  
  // Add topics list to navigate between them
  topics: any[] = [];
  currentTopicIndex: number = 0;
  
  // Subscription to handle route parameter changes
  private routeSubscription: Subscription;

  constructor(
    private courseService: CourseService,
    private subjectService: SubjectService,
    private chapterService: ChapterService,
    private topicService: TopicService,
    private contentService: ContentService,
    private route: ActivatedRoute,
    private router: Router,
    private sanitizer: DomSanitizer,
    public mathRendererService: MathRendererService,
    private mermaidService: MermaidService,
    private interactiveContentService: InteractiveContentService,
    private elementRef: ElementRef<HTMLElement>
  ) {
    // Extract route params
    this.courseId = +this.route.snapshot.paramMap.get('course_id')!;
    this.subjectId = +this.route.snapshot.paramMap.get('subject_id')!;
    this.chapterId = +this.route.snapshot.paramMap.get('chapter_id')!;
    this.topicId = +this.route.snapshot.paramMap.get('topic_id')!;
    
    // Initialize subscriptions
    this.routeSubscription = new Subscription();
  }

  ngOnInit() {
    // Subscribe to route parameter changes
    this.routeSubscription = this.route.paramMap.subscribe(params => {
      this.courseId = +params.get('course_id')!;
      this.subjectId = +params.get('subject_id')!;
      this.chapterId = +params.get('chapter_id')!;
      this.topicId = +params.get('topic_id')!;
      
      this.loadAllData();
    });
  }
  
  ngOnDestroy() {
    this.clearPollTimer();
    // Clean up subscriptions when component is destroyed
    if (this.routeSubscription) {
      this.routeSubscription.unsubscribe();
    }
    this.interactiveContentService.closeModal();
  }

  ngAfterViewChecked() {
    if (this.needsInteractiveEnhance) {
      this.enhanceInteractiveContent();
      this.needsInteractiveEnhance = false;
      setTimeout(() => this.enhanceInteractiveContent(), 500);
      setTimeout(() => this.enhanceInteractiveContent(), 1200);
    }
  }

  private enhanceInteractiveContent(): void {
    const host = this.elementRef.nativeElement;
    this.interactiveContentService.enhanceMermaidDiagrams(host);
    this.interactiveContentService.enhanceCodeBlocks(host);
  }

  private clearPollTimer(): void {
    if (this.pollTimerId) {
      clearTimeout(this.pollTimerId);
      this.pollTimerId = null;
    }
  }

  getGenerationStepState(stepKey: string): 'done' | 'active' | 'pending' {
    const order = ['outlining', 'writing', 'resolving_diagrams'];
    const currentIdx = order.indexOf(this.generationStage);
    const stepIdx = order.indexOf(stepKey);

    if (this.generationStage === 'completed') {
      return 'done';
    }
    if (currentIdx === -1) {
      return stepIdx === 0 ? 'active' : 'pending';
    }
    if (stepIdx < currentIdx) {
      return 'done';
    }
    if (stepIdx === currentIdx) {
      return 'active';
    }
    return 'pending';
  }
  
  loadAllData() {
    // Load course details
    this.courseService.getCourseDetails(this.courseId).subscribe({
      next: (course: any) => {
        this.courseName = course.name;
      },
      error: (err) => console.error('Error loading course details:', err)
    });
    
    // Load subject details
    this.subjectService.getSubjectDetails(this.courseId, this.subjectId).subscribe({
      next: (subject: any) => {
        this.subjectName = subject.name;
      },
      error: (err) => console.error('Error loading subject details:', err)
    });
    
    // Load chapter details
    this.chapterService.getChapterDetails(this.courseId, this.subjectId, this.chapterId).subscribe({
      next: (chapter: any) => {
        this.chapterName = chapter.name;
        
        // Load all topics for this chapter to enable navigation between topics
        this.loadTopics();
      },
      error: (err) => console.error('Error loading chapter details:', err)
    });

    // Load topic details
    this.topicService.getTopicDetails(this.courseId, this.subjectId, this.chapterId, this.topicId).subscribe({
      next: (topic: any) => {
        this.topicName = topic.name;
        this.loadContent(); // Load content once we have the topic
      },
      error: (err) => console.error('Error loading topic details:', err)
    });
  }

  loadTopics() {
    this.topicService.getTopics(this.courseId, this.subjectId, this.chapterId).subscribe({
      next: (topics: any[]) => {
        this.topics = topics;
        // Find the index of the current topic
        this.currentTopicIndex = this.topics.findIndex(topic => topic.id === this.topicId);
        // Set the current topic
        this.currentTopic = this.topics.find(topic => topic.id === this.topicId) || null;
      },
      error: (err) => console.error('Error loading topics:', err)
    });
  }

  loadContent() {
    this.contentService.getContent(this.courseId, this.subjectId, this.chapterId, this.topicId).subscribe({
      next: (content: any) => {
        this.content = this.prepareMarkdownContent(typeof content === 'string' ? content : content?.content);
        if (this.content) {
          this.needsInteractiveEnhance = true;
        }
        
        // If we have content, mark this topic as having content in our local data
        if (this.content && this.currentTopic) {
          this.currentTopic.has_content = true;
        }
      },
      error: (error) => {
        if (error?.status !== 404) {
          console.error('Error loading content:', error);
        }
        this.content = null;
      }
    });
  }
  
  // Helper method to fix common markdown rendering issues
  prepareMarkdownContent(content: string): string {
    if (!content) return '';

    // Ensure each heading has a proper space after the # symbol
    const formatted = content.replace(/^(#{1,6})([^ ])/gm, '$1 $2');

    return this.mermaidService.processMermaidInMarkdown(
      this.mathRendererService.processContent(formatted)
    );
  }

  generateContent() {
    // Show loading state
    this.clearPollTimer();
    this.isGenerating = true;
    this.generationStage = 'outlining';
    this.generationLabel = 'Starting content generation...';
    this.errorMessage = '';
    
    // Find the current topic to determine if updating or generating
    const currentTopic = this.topics.find(t => t.id === this.topicId);
    const actionVerb = currentTopic && currentTopic.has_content ? 'updating' : 'generating';
    
    // Trigger content generation for the topic
    this.contentService.generateContent(this.courseId, this.subjectId, this.chapterId, this.topicId).subscribe({
      next: (response: any) => {
        if (response?.stage) {
          this.generationStage = response.stage;
        }
        if (response?.status === 'generating') {
          this.pollForGeneratedContent(this.topicId, 0);
          return;
        }
        if (currentTopic) {
          currentTopic.has_content = true;
        }
        this.loadContent();
        this.isGenerating = false;
      },
      error: (error) => {
        console.error(`Error ${actionVerb} content:`, error);
        this.isGenerating = false;
        this.errorMessage = `Failed to ${actionVerb.replace('ing', '')} content. Please try again.`;
      }
    });
  }

  private pollForGeneratedContent(targetTopicId: number, attempt: number) {
    if (this.topicId !== targetTopicId) {
      this.clearPollTimer();
      this.isGenerating = false;
      return;
    }

    this.contentService.getGenerationStatus(this.courseId, this.subjectId, this.chapterId, targetTopicId).subscribe({
      next: (status: GenerationStatus) => {
        if (this.topicId !== targetTopicId) {
          return;
        }
        if (status?.stage) {
          this.generationStage = status.stage;
          this.generationLabel = status.label || status.detail || '';
        }
        if (status?.stage === 'failed') {
          this.clearPollTimer();
          this.isGenerating = false;
          this.errorMessage = status.detail || status.label || 'Content generation failed. Please try again.';
        }
      },
      error: () => {
        // Non-fatal: continue content polling
      }
    });

    this.contentService.getContent(this.courseId, this.subjectId, this.chapterId, targetTopicId).subscribe({
      next: (response: any) => {
        const text = typeof response === 'string'
          ? response
          : (response && typeof response === 'object' ? (response.content ?? null) : null);

        if (response && typeof response === 'object' && response.generation_status?.stage) {
          this.generationStage = response.generation_status.stage;
          this.generationLabel = response.generation_status.label || response.generation_status.detail || '';
        }

        if (!text) {
          if (attempt < 60 && this.isGenerating) {
            this.clearPollTimer();
            this.pollTimerId = setTimeout(() => this.pollForGeneratedContent(targetTopicId, attempt + 1), 3000);
          } else if (this.isGenerating) {
            this.isGenerating = false;
          }
          return;
        }

        this.clearPollTimer();
        this.generationStage = 'completed';
        this.content = this.prepareMarkdownContent(text);
        this.needsInteractiveEnhance = true;
        const currentTopic = this.topics.find(t => t.id === targetTopicId);
        if (currentTopic) {
          currentTopic.has_content = true;
        }
        this.isGenerating = false;
      },
      error: (err) => {
        if (err?.status === 404 && attempt < 60 && this.isGenerating) {
          this.clearPollTimer();
          this.pollTimerId = setTimeout(() => this.pollForGeneratedContent(targetTopicId, attempt + 1), 3000);
          return;
        }
        console.error('Error loading generated content:', err);
        this.clearPollTimer();
        this.isGenerating = false;
      }
    });
  }

  exportChapter(format: ExportFormat): void {
    const isPdf = format === 'html';
    if (isPdf) {
      this.isExportingPdf = true;
    } else {
      this.isExportingMarkdown = true;
    }
    this.errorMessage = '';

    const safeSlug = (this.chapterName || this.courseName || 'chapter')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '') || 'chapter';

    this.contentService.exportChapter(this.courseId, this.subjectId, this.chapterId, format).subscribe({
      next: (blob: Blob) => {
        if (isPdf) {
          blob.text().then((htmlText) => {
            const printWin = window.open('', '_blank');
            if (printWin) {
              printWin.document.open();
              printWin.document.write(htmlText);
              printWin.document.close();
              printWin.focus();
              setTimeout(() => printWin.print(), 300);
            } else {
              this.triggerBlobDownload(blob, `${safeSlug}.html`);
            }
            this.isExportingPdf = false;
          }).catch(() => {
            this.isExportingPdf = false;
            this.errorMessage = 'Failed to prepare PDF preview.';
          });
        } else {
          this.triggerBlobDownload(blob, `${safeSlug}.md`);
          this.isExportingMarkdown = false;
        }
      },
      error: (err) => {
        console.error('Error exporting chapter:', err);
        this.isExportingMarkdown = false;
        this.isExportingPdf = false;
        this.errorMessage = 'Failed to export chapter. Please try again.';
      }
    });
  }

  private triggerBlobDownload(blob: Blob, filename: string): void {
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  
  // Navigate to previous topic
  previousTopic() {
    if (this.currentTopicIndex > 0) {
      const prevTopic = this.topics[this.currentTopicIndex - 1];
      this.router.navigate([
        `/courses/${this.courseId}/subjects/${this.subjectId}/content/${prevTopic.id}`
      ]);
    }
  }
  
  // Navigate to next topic
  nextTopic() {
    if (this.currentTopicIndex < this.topics.length - 1) {
      const nextTopic = this.topics[this.currentTopicIndex + 1];
      this.router.navigate([
        `/courses/${this.courseId}/subjects/${this.subjectId}/content/${nextTopic.id}`
      ]);
    }
  }
  
  // Go back to topics list or to subject content view
  backToTopics() {
    this.router.navigate([`/courses/${this.courseId}/subjects/${this.subjectId}/content`]);
  }
}
