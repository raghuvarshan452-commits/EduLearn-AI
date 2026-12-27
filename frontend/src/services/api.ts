import {
  MaterialVerificationResult,
  YouTubeValidateResult,
  YouTubeStudyRecord,
  YouTubeStudyListItem,
} from '../types';

const API_BASE = '/api/v1';

function getAuthHeader(): HeadersInit {
  const token = localStorage.getItem('edufusion_token');
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const headers = {
    ...getAuthHeader(),
    ...options.headers,
  };

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let errorDetail = 'An error occurred';
    try {
      const err = await response.json();
      errorDetail = err.detail || err.message || errorDetail;
    } catch {
      // ignore
    }
    throw new Error(errorDetail);
  }

  if (response.status === 204 || response.status === 205) {
    return undefined as T;
  }

  const rawBody = await response.text();
  if (!rawBody) {
    return undefined as T;
  }

  return JSON.parse(rawBody) as T;
}

export const api = {
  // Auth
  register: (data: any) => request<any>('/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  login: (data: any) => request<any>('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  getMe: () => request<any>('/auth/me'),
  updateProfile: (data: any) => request<any>('/auth/me', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  updateEducationLevel: (education_level: 'school_class_10' | 'college') =>
    request<any>('/auth/education-level', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ education_level }),
    }),

  // Exams & Timetable
  uploadTimetable: async (formData: FormData) => {
    return request<any>('/exams/upload-timetable', {
      method: 'POST',
      body: formData,
    });
  },
  confirmTimetable: (exams: any[]) => request<any>('/exams/confirm-timetable', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(exams),
  }),
  listExams: () => request<any[]>('/exams/list'),
  listSubjects: () => request<any[]>('/exams/subjects'),
  getPriorities: () => request<any[]>('/exams/priorities'),

  // Materials & Topics
  verifyMaterial: (formData: FormData) => request<MaterialVerificationResult>('/materials/verify', {
    method: 'POST',
    body: formData,
  }),
  uploadMaterial: (subjectIdOrFormData: number | FormData, file?: File) => {
    let fd: FormData;
    if (subjectIdOrFormData instanceof FormData) {
      fd = subjectIdOrFormData;
    } else {
      fd = new FormData();
      fd.append('subject_id', subjectIdOrFormData.toString());
      if (file) fd.append('file', file);
    }
    return request<any>('/materials/upload', {
      method: 'POST',
      body: fd,
    });
  },
  listMaterials: (subjectId?: number) => request<any[]>(`/materials/list${subjectId ? `?subject_id=${subjectId}` : ''}`),
  listTopics: (subjectId?: number) => request<any[]>(`/materials/topics${subjectId ? `?subject_id=${subjectId}` : ''}`),
  deleteMaterial: (id: number) => request<any>(`/materials/${id}`, { method: 'DELETE' }),

  // Summaries
  generateSummary: (data: any) => request<any>('/summaries/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  listSummaries: (subjectId?: number, topicId?: number) => {
    const params = new URLSearchParams();
    if (subjectId) params.append('subject_id', subjectId.toString());
    if (topicId) params.append('topic_id', topicId.toString());
    return request<any[]>(`/summaries/list?${params.toString()}`);
  },
  getSummary: (id: number) => request<any>(`/summaries/${id}`),

  // Independent Question Bank (Phase 2E.5)
  listQuestionBank: (filters?: {
    subject_id?: number;
    topic_id?: number;
    question_type?: string;
    mark_allocation?: string;
    source_classification?: string;
    difficulty?: string;
    search?: string;
  }) => {
    const params = new URLSearchParams();
    if (filters?.subject_id) params.append('subject_id', filters.subject_id.toString());
    if (filters?.topic_id) params.append('topic_id', filters.topic_id.toString());
    if (filters?.question_type && filters.question_type !== 'all') params.append('question_type', filters.question_type);
    if (filters?.mark_allocation && filters.mark_allocation !== 'all') params.append('mark_allocation', filters.mark_allocation);
    if (filters?.source_classification && filters.source_classification !== 'all') params.append('source_classification', filters.source_classification);
    if (filters?.difficulty && filters.difficulty !== 'all') params.append('difficulty', filters.difficulty);
    if (filters?.search) params.append('search', filters.search);
    const qs = params.toString();
    return request<any[]>(`/question-bank${qs ? `?${qs}` : ''}`);
  },
  getQuestionBankItem: (id: number) => request<any>(`/question-bank/${id}`),
  createQuestionBankItem: (data: any) => request<any>('/question-bank', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  updateQuestionBankItem: (id: number, data: any) => request<any>(`/question-bank/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  deleteQuestionBankItem: (id: number) => request<void>(`/question-bank/${id}`, { method: 'DELETE' }),
  syncSummaryQuestions: (summaryId: number) => request<any>(`/question-bank/sync-from-summary/${summaryId}`, {
    method: 'POST',
  }),
  createFlashcardFromQuestion: (questionId: number) => request<any>(`/question-bank/${questionId}/to-flashcard`, {
    method: 'POST',
  }),
  createQuizFromQuestions: (data: {
    subject_id: number;
    topic_id?: number | null;
    question_ids?: number[];
    mark_allocation?: string;
    question_type?: string;
    num_questions?: number;
    title?: string;
  }) => request<any>('/question-bank/to-quiz', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),

  // Flashcards
  createFlashcard: (data: {
    subject_id: number;
    topic_id?: number | null;
    question: string;
    answer: string;
    card_type?: string;
    difficulty?: string;
    source_reference?: string;
  }) => request<any>('/flashcards', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  deleteFlashcard: (id: number) => request<void>(`/flashcards/${id}`, { method: 'DELETE' }),
  generateFlashcards: (data: any) => request<any[]>('/flashcards/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  listFlashcards: (subjectId?: number, topicId?: number, sourceType?: string, difficulty?: string) => {
    const params = new URLSearchParams();
    if (subjectId) params.append('subject_id', subjectId.toString());
    if (topicId) params.append('topic_id', topicId.toString());
    if (sourceType && sourceType !== 'all') params.append('source_type', sourceType);
    if (difficulty && difficulty !== 'all') params.append('difficulty', difficulty);
    return request<any[]>(`/flashcards/list?${params.toString()}`);
  },
  updateFlashcard: (id: number, data: any) => request<any>(`/flashcards/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  reviewFlashcard: (id: number, rating: string) => request<any>(`/flashcards/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rating }),
  }),
  deleteDeck: (subjectId: number, topicId?: number) => {
    const params = new URLSearchParams({ subject_id: subjectId.toString() });
    if (topicId) params.append('topic_id', topicId.toString());
    return request<any>(`/flashcards/deck?${params.toString()}`, {
      method: 'DELETE',
    });
  },

  // Quizzes
  generateQuiz: (data: any) => request<any>('/quizzes/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  listQuizzes: (subjectId?: number, sourceType?: string) => {
    const params = new URLSearchParams();
    if (subjectId) params.append('subject_id', subjectId.toString());
    if (sourceType && sourceType !== 'all') params.append('source_type', sourceType);
    const qs = params.toString();
    return request<any[]>(`/quizzes/list${qs ? `?${qs}` : ''}`);
  },
  getQuiz: (id: number) => request<any>(`/quizzes/${id}`),
  submitQuizAttempt: (data: any) => request<any>('/quizzes/submit', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),

  // Calendar
  getActiveCalendar: () => request<any>('/calendar/active'),
  syncFlashcardReviews: () => request<any>('/calendar/sync-flashcard-reviews', { method: 'POST' }),
  generateCalendar: (data: any) => request<any>('/calendar/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  getReschedulePreview: () => request<any>('/calendar/reschedule-preview'),
  rescheduleMissed: () => request<any>('/calendar/reschedule-missed', { method: 'POST' }),
  createTask: (data: {
    subject_id: number;
    topic_id?: number | null;
    scheduled_date: string;
    title: string;
    task_type?: string;
    estimated_duration_min?: number;
    priority?: string;
    adaptive_reason?: string;
  }) => request<any>('/calendar/tasks', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  updateTask: (id: number, data: any) => request<any>(`/calendar/tasks/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  deleteTask: (id: number) => request<void>(`/calendar/tasks/${id}`, { method: 'DELETE' }),
  getCalendarAudits: () => request<any[]>('/calendar/audits'),
  updateExam: (id: number, data: any) => request<any>(`/exams/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  deleteExam: (id: number) => request<void>(`/exams/${id}`, { method: 'DELETE' }),

  // Analytics & Coach
  getAnalyticsOverview: () => request<any>('/analytics/overview'),
  getWhatToStudyNext: () => request<any>('/coach/what-to-study-next'),
  getRecommendations: () => request<any[]>('/coach/recommendations'),
  explainTask: (taskId: number) => request<any>(`/coach/explain-task/${taskId}`),
  explainQuestion: (questionId: number) => request<any>(`/coach/explain-question/${questionId}`),

  // Dashboard Summary (Real Data)
  getDashboardSummary: () => request<any>('/dashboard/summary'),

  // Demo Seed
  seedDemo: () => request<any>('/demo/seed', { method: 'POST' }),

  // YouTube Learning Studio
  validateYoutubeUrl: (url: string) => request<YouTubeValidateResult>('/youtube/validate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  }),
  analyzeYoutubeVideo: (url: string, forceRegenerate: boolean = false) => request<YouTubeStudyRecord>('/youtube/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, force_regenerate: forceRegenerate }),
  }),
  uploadYoutubeMedia: (formData: FormData) => request<YouTubeStudyRecord>('/youtube/upload-media', {
    method: 'POST',
    body: formData,
  }),
  listYoutubeVideos: () => request<YouTubeStudyListItem[]>('/youtube/list'),
  getYoutubeVideo: (id: number) => request<YouTubeStudyRecord>(`/youtube/${id}`),
  updateYoutubeAssociation: (id: number, data: { subject_id?: number | null; topic_id?: number | null }) =>
    request<YouTubeStudyRecord>(`/youtube/${id}/association`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteYoutubeVideo: (id: number) => request<void>(`/youtube/${id}`, { method: 'DELETE' }),
  askYoutubeLecture: (recordId: number, data: { question: string; mode?: string; history?: Array<{ role: string; content: string }> }) =>
    request<any>(`/youtube/${recordId}/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  listYoutubeFlashcards: (recordId: number) => request<any[]>(`/youtube/${recordId}/flashcards`),
  generateYoutubeFlashcards: (recordId: number, data: { subject_id?: number; topic_id?: number | null; count?: number; difficulty?: string; topic_filter?: string; regenerate?: boolean }) =>
    request<any[]>(`/youtube/${recordId}/flashcards`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  listYoutubeQuizzes: (recordId: number) => request<any[]>(`/youtube/${recordId}/quizzes`),
  generateYoutubeQuiz: (recordId: number, data: { subject_id?: number; topic_id?: number | null; selected_topics?: string[]; num_questions?: number; difficulty?: string; question_format?: string; regenerate?: boolean }) =>
    request<any>(`/youtube/${recordId}/quiz`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),

  // Data-Grounded Knowledge Map (Phase 2E.4)
  getKnowledgeMap: (subjectId?: number) =>
    request<any>(`/knowledge-map${subjectId ? `?subject_id=${subjectId}` : ''}`),
  getKnowledgeMapTopic: (topicId: number) =>
    request<any>(`/knowledge-map/topics/${topicId}`),

  // TN Class 10 School Mode
  getSchoolProfile: () => request<{ exists: boolean; profile: any | null }>('/school/profile'),
  upsertSchoolProfile: (data: any) =>
    request<any>('/school/profile', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  getSchoolDashboard: () => request<any>('/school/dashboard'),
  getSchoolSubjects: (medium?: string) =>
    request<any>(`/school/subjects${medium ? `?medium=${encodeURIComponent(medium)}` : ''}`),
  getSchoolChapters: (subject: string, medium?: string) => {
    const params = new URLSearchParams({ subject });
    if (medium) params.append('medium', medium);
    return request<any>(`/school/chapters?${params.toString()}`);
  },
  getSchoolChapterDetail: (chapterId: string) => request<any>(`/school/chapters/${encodeURIComponent(chapterId)}`),
  updateSchoolChapterProgress: (chapterId: string, data: any) =>
    request<any>(`/school/chapters/${encodeURIComponent(chapterId)}/progress`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  getSchoolBookBack: (filters: Record<string, any> = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') params.append(k, String(v));
    });
    return request<any>(`/school/book-back?${params.toString()}`);
  },
  recordSchoolQuestionPractice: (questionId: string, data: any) =>
    request<any>(`/school/book-back/${encodeURIComponent(questionId)}/practice`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  resolveSchoolBookBackAnswer: (
    questionId: string,
    opts: { force_regenerate?: boolean; improve_verified?: boolean } = {}
  ) => {
    const params = new URLSearchParams();
    if (opts.force_regenerate) params.append('force_regenerate', 'true');
    if (opts.improve_verified) params.append('improve_verified', 'true');
    const qs = params.toString();
    return request<any>(
      `/school/book-back/${encodeURIComponent(questionId)}/answer${qs ? `?${qs}` : ''}`,
      { method: 'POST' }
    );
  },
  getSchoolImportantQuestions: (filters: Record<string, any> = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') params.append(k, String(v));
    });
    return request<any>(`/school/important-questions?${params.toString()}`);
  },
  listSchoolExams: () => request<any[]>('/school/exams'),
  createSchoolExam: (data: any) =>
    request<any>('/school/exams', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteSchoolExam: (examId: number) => request<void>(`/school/exams/${examId}`, { method: 'DELETE' }),
  getSchoolPlanner: () => request<any[]>('/school/planner'),
  generateSchoolPlan: (data: any) =>
    request<any>('/school/planner/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  createSchoolSession: (data: any) =>
    request<any>('/school/planner/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  updateSchoolSession: (sessionId: number, data: any) =>
    request<any>(`/school/planner/sessions/${sessionId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteSchoolSession: (sessionId: number) => request<void>(`/school/planner/sessions/${sessionId}`, { method: 'DELETE' }),
};
