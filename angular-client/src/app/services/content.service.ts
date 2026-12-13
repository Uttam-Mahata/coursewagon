import { Injectable } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Observable } from 'rxjs';
import { tap } from 'rxjs/operators';
import { environment } from '../../environments/environment';
import { CacheService } from './cache.service';

export type GenerationStage = 'queued' | 'outlining' | 'writing' | 'resolving_diagrams' | 'completed' | 'failed';

export interface GenerationStatus {
  topic_id?: number;
  stage: GenerationStage | string;
  label?: string;
  detail?: string;
  updated_at?: string;
}

export type ExportFormat = 'markdown' | 'html';

@Injectable({
  providedIn: 'root'
})
export class ContentService {
  private apiUrl = environment.courseApiUrl;

  constructor(
    private http: HttpClient,
    private cacheService: CacheService
  ) { }
  
  generateContent(courseId: number, subjectId: number, chapterId: number, topicId: number): Observable<any> {
    return this.http.post(`${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/generate_content`, {}).pipe(
      tap(() => {
        // Invalidate content cache after generation
        const cachePattern = `http:${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`;
        this.cacheService.invalidate(cachePattern);
      })
    );
  }

  getContent(courseId: number, subjectId: number, chapterId: number, topicId: number): Observable<any> {
    return this.http.get(`${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`);
  }

  getGenerationStatus(courseId: number, subjectId: number, chapterId: number, topicId: number): Observable<GenerationStatus> {
    const headers = new HttpHeaders({ 'X-Skip-Cache': 'true' });
    return this.http.get<GenerationStatus>(
      `${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/generation_status`,
      { headers }
    );
  }

  exportCourse(courseId: number, format: ExportFormat = 'markdown'): Observable<Blob> {
    const headers = new HttpHeaders({ 'X-Skip-Cache': 'true' });
    return this.http.get(`${this.apiUrl}/${courseId}/export?format=${format}`, {
      headers,
      responseType: 'blob'
    });
  }

  exportChapter(courseId: number, subjectId: number, chapterId: number, format: ExportFormat = 'markdown'): Observable<Blob> {
    const headers = new HttpHeaders({ 'X-Skip-Cache': 'true' });
    return this.http.get(
      `${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/export?format=${format}`,
      { headers, responseType: 'blob' }
    );
  }

  // New CRUD operations
  createContentManual(courseId: number, subjectId: number, chapterId: number, topicId: number, contentText: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`,
      { content: contentText }
    ).pipe(
      tap(() => {
        // Invalidate content cache after creation
        const cachePattern = `http:${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`;
        this.cacheService.invalidate(cachePattern);
      })
    );
  }

  updateContent(courseId: number, subjectId: number, chapterId: number, topicId: number, contentText: string): Observable<any> {
    return this.http.put(`${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`,
      { content: contentText }
    ).pipe(
      tap(() => {
        // Invalidate content cache after update
        const cachePattern = `http:${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`;
        this.cacheService.invalidate(cachePattern);
      })
    );
  }

  deleteContent(courseId: number, subjectId: number, chapterId: number, topicId: number): Observable<any> {
    return this.http.delete(`${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`).pipe(
      tap(() => {
        // Invalidate content cache after deletion
        const cachePattern = `http:${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`;
        this.cacheService.invalidate(cachePattern);
      })
    );
  }

  // Video operations
  uploadVideo(courseId: number, subjectId: number, chapterId: number, topicId: number, videoFile: File): Observable<any> {
    const formData = new FormData();
    formData.append('video', videoFile);

    return this.http.post(`${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/video`, formData).pipe(
      tap(() => {
        // Invalidate content cache after video upload
        const cachePattern = `http:${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`;
        this.cacheService.invalidate(cachePattern);
      })
    );
  }

  deleteVideo(courseId: number, subjectId: number, chapterId: number, topicId: number): Observable<any> {
    return this.http.delete(`${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/video`).pipe(
      tap(() => {
        // Invalidate content cache after video deletion
        const cachePattern = `http:${this.apiUrl}/${courseId}/subjects/${subjectId}/chapters/${chapterId}/topics/${topicId}/content`;
        this.cacheService.invalidate(cachePattern);
      })
    );
  }
}
