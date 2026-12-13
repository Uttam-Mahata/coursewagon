import { Component, OnInit } from '@angular/core';
import { Router, RouterModule } from '@angular/router';
import { CourseService, ContentMode, CONTENT_MODE_OPTIONS } from '../services/course.service';
import { AuthService } from '../services/auth/auth.service';
import { 
  faExclamationTriangle, faExclamationCircle, faBook, faMagic, 
  faChalkboardTeacher, faBrain, faTasks, faMobileAlt, faClock, faKey,
  faMicrophone, faStop, faPlay, faTrash, faCheckCircle
} from '@fortawesome/free-solid-svg-icons';
import { FormBuilder, FormGroup, Validators, ReactiveFormsModule } from '@angular/forms';
import { CommonModule } from '@angular/common';
import { FontAwesomeModule } from '@fortawesome/angular-fontawesome';

@Component({
    selector: 'app-course',
    templateUrl: './course.component.html',
    styleUrls: ['./course.component.css'],
    standalone: true,
    imports: [CommonModule, ReactiveFormsModule, FontAwesomeModule, RouterModule]
})
export class CourseComponent implements OnInit {
  courseForm: FormGroup;
  isLoading: boolean = false;
  errorMessage: string = '';
  isApiKeyError: boolean = false;

  faExclamationTriangle = faExclamationTriangle;
  faExclamationCircle = faExclamationCircle;
  faBook = faBook;
  faMagic = faMagic;
  faChalkboardTeacher = faChalkboardTeacher;
  faBrain = faBrain;
  faTasks = faTasks;
  faMobileAlt = faMobileAlt;
  faClock = faClock;
  faKey = faKey;
  faMicrophone = faMicrophone;
  faStop = faStop;
  faPlay = faPlay;
  faTrash = faTrash;
  faCheckCircle = faCheckCircle;

  isRecording: boolean = false;
  mediaRecorder: MediaRecorder | null = null;
  audioBlob: Blob | null = null;
  audioChunks: BlobPart[] = [];
  contentModeOptions = CONTENT_MODE_OPTIONS;

  constructor(
    private courseService: CourseService, 
    private router: Router,
    private authService: AuthService,
    private formBuilder: FormBuilder
  ) {
    this.courseForm = this.formBuilder.group({
      courseName: ['', Validators.required],
      contentMode: ['auto']
    });
  }

  ngOnInit() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      console.warn('Audio recording not supported in this browser');
    }
  }

  generateCourse() {
    if (this.courseForm.invalid) {
      this.errorMessage = 'Course name is required';
      return;
    }

    this.isLoading = true;
    this.errorMessage = '';
    this.isApiKeyError = false;

    const courseName = this.courseForm.value.courseName;
    const contentMode: ContentMode = this.courseForm.value.contentMode || 'auto';
    this.courseService.addCourse(courseName, contentMode).subscribe({
      next: () => {
        this.isLoading = false;
        this.router.navigate(['/courses']);
      },
      error: (error) => {
        this.isLoading = false;
        console.error('Error creating course:', error);
        if (error.status === 403) {
          this.isApiKeyError = true;
          this.errorMessage = error.error?.detail || 'Gemini API key not configured. Add your key in Profile → API Key.';
        } else {
          this.errorMessage = error.error?.detail || error.error?.error || 'Failed to create course. Please try again.';
        }
      }
    });
  }

  navigateToProfile() {
    this.router.navigate(['/profile']);
  }

  async startRecording() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      this.mediaRecorder = new MediaRecorder(stream);
      this.audioChunks = [];
      
      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          this.audioChunks.push(event.data);
        }
      };
      
      this.mediaRecorder.onstop = () => {
        this.audioBlob = new Blob(this.audioChunks, { type: 'audio/wav' });
        // Stop all tracks to release microphone
        stream.getTracks().forEach(track => track.stop());
      };
      
      this.mediaRecorder.start();
      this.isRecording = true;
      this.errorMessage = '';
      
    } catch (error) {
      console.error('Error starting recording:', error);
      this.errorMessage = 'Unable to access microphone. Please check permissions.';
    }
  }

  stopRecording() {
    if (this.mediaRecorder && this.isRecording) {
      this.mediaRecorder.stop();
      this.isRecording = false;
    }
  }

  playRecording() {
    if (this.audioBlob) {
      const audioUrl = URL.createObjectURL(this.audioBlob);
      const audio = new Audio(audioUrl);
      audio.play();
    }
  }

  clearRecording() {
    this.audioBlob = null;
    this.audioChunks = [];
    this.errorMessage = '';
  }

  generateCourseFromAudio() {
    if (!this.audioBlob) {
      this.errorMessage = 'No audio recording found';
      return;
    }

    this.isLoading = true;
    this.errorMessage = '';

    const contentMode: ContentMode = this.courseForm.value.contentMode || 'auto';
    this.courseService.addCourseFromAudio(this.audioBlob, contentMode).subscribe({
      next: (response) => {
        this.isLoading = false;
        this.router.navigate(['/courses']);
      },
      error: (error) => {
        this.isLoading = false;
        console.error('Error creating course from audio:', error);
        if (error.status === 403) {
          this.isApiKeyError = true;
          this.errorMessage = error.error?.detail || 'Gemini API key not configured. Add your key in Profile → API Key.';
        } else {
          this.errorMessage = error.error?.detail || error.error?.error || 'Failed to create course from audio. Please try again.';
        }
      }
    });
  }
}
