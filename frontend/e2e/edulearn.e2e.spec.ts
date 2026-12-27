import { test, expect, Page } from '@playwright/test';
import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';

const COLLEGE_EMAIL = 'phase2h_college@example.com';
const SCHOOL_EMAIL = 'phase2h_school@example.com';
const TEST_PASS = 'Phase2HPass123!';
const SCREENSHOT_DIR =
  process.env.PHASE2H_SCREENSHOT_DIR ||
  'C:\\Users\\raghu\\.gemini\\antigravity\\brain\\b86bc1a7-d040-43a9-9151-13b40d4b4208\\scratch\\phase2h_env\\screenshots';

function screenshotPath(name: string): string {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  return path.join(SCREENSHOT_DIR, name);
}

async function signIn(page: Page, email: string, password: string) {
  await page.goto('/');
  await page.evaluate(() => {
    localStorage.clear();
    sessionStorage.clear();
  });
  await page.reload();
  await page.locator('#auth-email').fill(email);
  await page.locator('#auth-password').fill(password);
  await page.getByRole('button', { name: 'Sign In', exact: true }).click();
}

test.describe('EduLearn AI — Phase 2H Complete User Workflow E2E Suite', () => {
  test('Auth & Onboarding: Registration, Education Level persistence across reload, and Logout', async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()); });

    await page.goto('/');
    await expect(page.getByRole('button', { name: 'Sign In', exact: true })).toBeVisible();

    await page.getByRole('button', { name: /Sign Up/i }).click();
    const freshEmail = `phase2h_${Date.now()}@example.com`;
    await page.locator('#auth-fullname').fill('Phase 2H Fresh Student');
    await page.locator('#auth-email').fill(freshEmail);
    await page.locator('#auth-password').fill('Phase2HPass123!');
    await page.getByRole('button', { name: /Create Student Account/i }).click();

    await expect(page.getByText(/Choose your education level/i)).toBeVisible();
    await page.getByRole('button', { name: /College Student/i }).click();
    await page.getByRole('button', { name: /Continue/i }).click();

    await page.reload();
    await expect(page.getByRole('button', { name: 'Sign In', exact: true })).not.toBeVisible();

    await page.evaluate(() => localStorage.removeItem('edufusion_token'));
    await page.reload();
    await expect(page.getByRole('button', { name: 'Sign In', exact: true })).toBeVisible();
    expect(consoleErrors).toEqual([]);
  });

  test('Workflow A: Smart Summary generation (mocked offline), provenance badges, Question Bank & Flashcards SM-2', async ({ page }) => {
    const consoleErrors: string[] = [];
    const unexpectedHttpErrors: string[] = [];
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()); });
    page.on('response', (r) => {
      if (r.status() >= 400) unexpectedHttpErrors.push(`${r.status()} ${r.url()}`);
    });

    await signIn(page, COLLEGE_EMAIL, TEST_PASS);
    await expect(page.getByText(/Welcome back/i)).toBeVisible();

    await page.getByRole('button', { name: 'Smart Summaries' }).click();
    await expect(page.getByText('Saved Summaries')).toBeVisible();

    // Verify subject auto-selection & 3 distinct provenance badges (UNKNOWN never labeled Verified)
    await expect(page.getByRole('button', { name: 'Operating Systems' })).toBeVisible();
    await expect(page.getByText('Verified', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('AI Enriched', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('Unknown', { exact: true }).first()).toBeVisible();

    // Select an ungenerated topic ("Memory Paging") and trigger controlled mocked summary generation
    await page.getByRole('button', { name: /Memory Paging/i }).first().click();

    const mockedSummary = {
      id: 999,
      user_id: 1,
      subject_id: 1,
      topic_id: 3,
      mode: 'exam_notes',
      title: 'Memory Paging Exam Notes',
      content_markdown: '## Paging Fundamentals\nPaging maps logical pages to physical frames using a page table and TLB.',
      key_definitions: [{ term: 'TLB', definition: 'Translation Lookaside Buffer caches recent page translations.' }],
      formulas: [],
      source_references: [{ source: 'os_unit1.txt', excerpt: 'Paging divides memory into fixed-size frames' }],
      source_classification: 'SOURCE_VERIFIED',
      created_at: new Date().toISOString(),
    };

    let generatedMockSummary = false;
    await page.route('**/api/v1/summaries/generate', async (route) => {
      generatedMockSummary = true;
      await new Promise((res) => setTimeout(res, 250));
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(mockedSummary),
      });
    });
    await page.route((url) => url.pathname.includes('/api/v1/summaries') && !url.pathname.includes('/generate'), async (route) => {
      if (generatedMockSummary && route.request().method() === 'GET') {
        const realResp = await route.fetch();
        const existing = await realResp.json();
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([mockedSummary, ...(Array.isArray(existing) ? existing : [])]),
        });
      } else {
        await route.continue();
      }
    });

    const synthBtn = page.getByRole('button', { name: /Synthesize Study Notes|Refresh Notes/i }).first();
    await synthBtn.click();
    await expect(page.getByText(/Analyzing syllabus topic|Synthesizing/i).first()).toBeVisible();
    await expect(page.getByText(/Paging maps logical pages to physical frames/i).first()).toBeVisible();
    expect(generatedMockSummary).toBe(true);
    await page.unroute('**/api/v1/summaries/generate');
    await page.unroute((url) => url.pathname.includes('/api/v1/summaries') && !url.pathname.includes('/generate'));

    // Verify saved summary retrieval still works cleanly
    await page.getByRole('button', { name: /Deadlocks Deep Dive/i }).click();
    await expect(page.getByText(/Four Coffman conditions must hold simultaneously/i).first()).toBeVisible();
    await page.screenshot({ path: screenshotPath('workflow_a_smart_summary.png'), fullPage: false });

    // Question Bank retrieval, filtering & Add to Flashcards -> SM-2 review
    await page.getByRole('button', { name: 'Question Bank' }).click();
    await expect(page.getByText('Independent Question Bank')).toBeVisible();
    await page.getByLabel('Filter Question Bank by Marks').selectOption('2 Marks');
    await expect(page.getByText(/fixed time quantum/i)).toBeVisible();
    await page.getByRole('button', { name: 'Add to Flashcards' }).first().click();
    await expect(page.getByText(/Added to Flashcards/i)).toBeVisible();

    await page.getByRole('button', { name: 'Flashcards', exact: true }).click();
    await expect(page.getByText(/Turnaround Time|fixed time quantum/i).first()).toBeVisible();
    await page.locator('[class*="cursor-pointer"]').first().click();
    const goodBtn = page.getByRole('button', { name: /Good/i }).first();
    if (await goodBtn.isVisible()) {
      const [reviewResp] = await Promise.all([
        page.waitForResponse((r) => r.url().includes('/api/v1/flashcards/') && r.request().method() === 'PUT'),
        goodBtn.click(),
      ]);
      expect(reviewResp.status()).toBe(200);
    }

    expect(consoleErrors).toEqual([]);
    expect(unexpectedHttpErrors).toEqual([]);
  });

  test('Workflow B: Question Bank -> Practice as Quiz -> Answer, Navigate, Submit & Score Verification', async ({ page }) => {
    const consoleErrors: string[] = [];
    const unexpectedHttpErrors: string[] = [];
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()); });
    page.on('response', (r) => {
      if (r.status() >= 400) unexpectedHttpErrors.push(`${r.status()} ${r.url()}`);
    });

    await signIn(page, COLLEGE_EMAIL, TEST_PASS);
    await expect(page.getByText(/Welcome back/i)).toBeVisible();

    await page.getByRole('button', { name: 'Smart Summaries' }).click();
    await page.getByRole('button', { name: 'Question Bank' }).click();
    await expect(page.getByText('Independent Question Bank')).toBeVisible();

    const [createQuizResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes('/api/v1/question-bank/to-quiz') && r.request().method() === 'POST'),
      page.getByRole('button', { name: 'Practice as Quiz' }).click(),
    ]);
    expect(createQuizResp.status()).toBe(200);

    // Verify exam interface, timer, and question counter render
    await expect(page.getByText(/Question 1 of 3/i).first()).toBeVisible();
    await expect(page.getByRole('button', { name: 'Submit Quiz' })).toBeVisible();

    // Answer Q1 (directly select from the MCQ options container)
    const main = page.locator('main');
    const optionButtons = main.locator('div.space-y-2\\.5 > button');
    await optionButtons.nth(1).click();
    await expect(page.getByText(/1 answered/i)).toBeVisible();

    // Navigate to Q2, select answer, navigate back to Q1 and verify Q1 selection persisted
    await page.getByRole('button', { name: /Next/i }).click();
    await expect(page.getByText(/Question 2 of 3/i).first()).toBeVisible();
    await optionButtons.nth(2).click();
    await expect(page.getByText(/2 answered/i)).toBeVisible();

    await page.getByRole('button', { name: /Previous/i }).click();
    await expect(page.getByText(/Question 1 of 3/i).first()).toBeVisible();
    await expect(page.getByText(/2 answered/i)).toBeVisible();

    // Jump to Q3 via Question Palette & select answer
    await main.getByRole('button', { name: '3', exact: true }).click();
    await expect(page.getByText(/Question 3 of 3/i).first()).toBeVisible();
    await optionButtons.nth(1).click();
    await expect(page.getByText('Progress: 100% (3 answered)')).toBeVisible();

    // Submit Quiz & verify real POST /api/v1/quizzes/submit response + results screen
    await page.getByRole('button', { name: /Review & Submit/i }).click();
    await expect(page.getByText('Submit Assessment?')).toBeVisible();

    const [submitResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes('/api/v1/quizzes/submit') && r.request().method() === 'POST'),
      page.getByRole('button', { name: 'Confirm & Submit' }).click(),
    ]);
    expect(submitResp.status()).toBe(200);
    const submitData = await submitResp.json();
    expect(typeof submitData.score_pct).toBe('number');
    expect(submitData.total_questions).toBe(3);

    await expect(page.getByText('Assessment Complete')).toBeVisible();
    await expect(page.getByText('Question-wise Assessment Review')).toBeVisible();
    await page.screenshot({ path: screenshotPath('workflow_b_quiz_result.png'), fullPage: false });

    expect(consoleErrors).toEqual([]);
    expect(unexpectedHttpErrors).toEqual([]);
  });

  test('Workflow C: Calendar Task CRUD — Create, Mark Completed (completed_at set), Revert (completed_at null), Delete', async ({ page }) => {
    const consoleErrors: string[] = [];
    const unexpectedHttpErrors: string[] = [];
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()); });
    page.on('response', (r) => {
      if (r.status() >= 400) unexpectedHttpErrors.push(`${r.status()} ${r.url()}`);
    });

    await signIn(page, COLLEGE_EMAIL, TEST_PASS);
    await expect(page.getByText(/Welcome back/i)).toBeVisible();

    await page.getByRole('button', { name: 'Study Calendar' }).click();
    await expect(page.getByText('Deadlock Avoidance Review')).toBeVisible();

    // 1. Create a new task
    const taskTitle = `Phase 2H E2E Task ${Date.now()}`;
    await page.getByRole('button', { name: /Add Task/i }).click();
    await expect(page.getByText('Add Study Task')).toBeVisible();
    await page.getByPlaceholder(/DBMS: Normalization Practice/i).fill(taskTitle);

    const [createResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes('/api/v1/calendar/tasks') && r.request().method() === 'POST'),
      page.getByRole('button', { name: 'Create Task' }).click(),
    ]);
    expect(createResp.status()).toBeGreaterThanOrEqual(200);
    expect(createResp.status()).toBeLessThan(300);
    const createdTask = await createResp.json();
    expect(createdTask.title).toBe(taskTitle);
    await expect(page.getByText(taskTitle).first()).toBeVisible();

    // 2. Mark task completed -> verify completed_at populated
    const taskCard = page.locator('div').filter({ hasText: taskTitle }).filter({ has: page.getByRole('button', { name: `Delete task ${taskTitle}` }) }).last();
    const toggleBtn = taskCard.locator('button').first();

    const [completeResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes(`/api/v1/calendar/tasks/${createdTask.id}`) && r.request().method() === 'PUT'),
      toggleBtn.click(),
    ]);
    expect(completeResp.status()).toBe(200);
    const completedData = await completeResp.json();
    expect(completedData.status).toBe('Completed');
    expect(completedData.completed_at).toBeTruthy();

    // 3. Revert task to Upcoming -> verify completed_at reset to null
    const [revertResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes(`/api/v1/calendar/tasks/${createdTask.id}`) && r.request().method() === 'PUT'),
      toggleBtn.click(),
    ]);
    expect(revertResp.status()).toBe(200);
    const revertedData = await revertResp.json();
    expect(revertedData.status).toBe('Upcoming');
    expect(revertedData.completed_at).toBeNull();
    await page.screenshot({ path: screenshotPath('workflow_c_calendar_crud.png'), fullPage: false });

    // 4. Delete task -> verify removal
    await page.getByRole('button', { name: `Delete task ${taskTitle}` }).click();
    await expect(page.getByText('Delete Study Task')).toBeVisible();
    const [deleteResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes(`/api/v1/calendar/tasks/${createdTask.id}`) && r.request().method() === 'DELETE'),
      page.getByRole('button', { name: 'Delete Task', exact: true }).click(),
    ]);
    expect(deleteResp.status()).toBeGreaterThanOrEqual(200);
    expect(deleteResp.status()).toBeLessThan(300);
    await expect(page.getByRole('button', { name: `Delete task ${taskTitle}` })).toHaveCount(0);

    expect(consoleErrors).toEqual([]);
    expect(unexpectedHttpErrors).toEqual([]);
  });

  test('Workflow D: Study Materials 2-step Upload (.txt), Topic Listing & Safe Deletion', async ({ page }) => {
    const consoleErrors: string[] = [];
    const unexpectedHttpErrors: string[] = [];
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()); });
    page.on('response', (r) => {
      if (r.status() >= 400) unexpectedHttpErrors.push(`${r.status()} ${r.url()}`);
    });

    await signIn(page, COLLEGE_EMAIL, TEST_PASS);
    await expect(page.getByText(/Welcome back/i)).toBeVisible();

    await page.getByRole('button', { name: 'Study Materials' }).click();
    await expect(page.getByText('os_unit1.txt')).toBeVisible();

    const fileName = `phase2h_os_unit2_${Date.now()}.txt`;
    const tmpFile = path.join(os.tmpdir(), fileName);
    fs.writeFileSync(
      tmpFile,
      'Operating Systems\nUNIT 1: Virtual Memory & Page Replacement\nDemand Paging loads pages into physical memory frames only when referenced.\nLRU Page Replacement evicts the least recently used frame.\n'
    );

    try {
      await page.locator('input[type="file"]').first().setInputFiles(tmpFile);
      const [verifyResp] = await Promise.all([
        page.waitForResponse((r) => r.url().includes('/api/v1/materials/verify') && r.request().method() === 'POST'),
        page.getByRole('button', { name: /Verify Study Material/i }).click(),
      ]);
      expect(verifyResp.status()).toBe(200);
      const verifyData = await verifyResp.json();

      if (verifyData.verification_status === 'MISMATCH') {
        await page.locator('input[type="checkbox"]').first().check();
      }
      const proceedBtn = page.getByRole('button', {
        name: /Continue & Extract Syllabus|Proceed with Confirmed Override|Proceed & Extract Anyway/i,
      });
      await expect(proceedBtn).toBeEnabled();

      const [uploadResp] = await Promise.all([
        page.waitForResponse((r) => r.url().includes('/api/v1/materials/upload') && r.request().method() === 'POST'),
        proceedBtn.click(),
      ]);
      expect(uploadResp.status()).toBe(200);
      await expect(page.getByText(fileName).first()).toBeVisible();
      await page.screenshot({ path: screenshotPath('workflow_d_materials_crud.png'), fullPage: false });

      // Delete the uploaded test material via UI confirmation modal
      await page.getByRole('button', { name: `Delete material ${fileName}` }).click();
      await expect(page.getByText('Delete Study Material')).toBeVisible();
      const [deleteResp] = await Promise.all([
        page.waitForResponse((r) => r.url().includes('/api/v1/materials/') && r.request().method() === 'DELETE'),
        page.getByRole('button', { name: 'Delete Material', exact: true }).click(),
      ]);
      expect(deleteResp.status()).toBe(200);
      await expect(page.getByRole('button', { name: `Delete material ${fileName}` })).toHaveCount(0);
    } finally {
      if (fs.existsSync(tmpFile)) fs.unlinkSync(tmpFile);
    }

    expect(consoleErrors).toEqual([]);
    expect(unexpectedHttpErrors).toEqual([]);
  });

  test('Workflow E: YouTube URL Validation, Mocked Analysis, Subject/Topic Association, Knowledge Map, Analytics & Responsive', async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()); });

    await signIn(page, COLLEGE_EMAIL, TEST_PASS);
    await expect(page.getByText(/Welcome back/i)).toBeVisible();

    await page.getByRole('button', { name: 'YouTube Studio' }).click();
    await expect(page.getByText('Deadlocks Explained')).toBeVisible();

    // 1. Invalid URL validation feedback
    const urlInput = page.getByPlaceholder(/https:\/\/www\.youtube\.com\/watch/i);
    await urlInput.fill('https://example.com/not-a-youtube-video');
    await page.getByRole('button', { name: 'Analyze Video' }).click();
    await expect(page.getByText(/Unsupported URL domain|Only official YouTube links/i).first()).toBeVisible();

    // 2. Valid URL -> controlled mocked analysis (no live Gemini/YouTube network call)
    await page.route('**/api/v1/youtube/validate', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          valid: true,
          video_id: '9bZkp7q19f0',
          already_processed: false,
          existing_record_id: null,
          message: 'Valid YouTube URL',
        }),
      });
    });
    await page.route('**/api/v1/youtube/analyze', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 999,
          user_id: 1,
          subject_id: null,
          topic_id: null,
          video_id: '9bZkp7q19f0',
          video_url: 'https://www.youtube.com/watch?v=9bZkp7q19f0',
          title: 'Memory Paging Lecture (Mocked)',
          channel_name: 'OS Academy',
          duration_seconds: 420,
          source_type: 'youtube_transcript',
          transcript_language: 'en',
          smart_notes: { overview: 'Paging eliminates external fragmentation.' },
          exam_questions: { '2_mark': [], '5_mark': [], '10_mark': [] },
          knowledge_map: { topics: [] },
          status: 'completed',
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.route('**/api/v1/youtube/999/**', async (route) => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
    });

    await urlInput.fill('https://www.youtube.com/watch?v=9bZkp7q19f0');
    await page.getByRole('button', { name: 'Analyze Video' }).click();
    await expect(page.getByText('Memory Paging Lecture (Mocked)')).toBeVisible();
    await page.unroute('**/api/v1/youtube/validate');
    await page.unroute('**/api/v1/youtube/analyze');
    await page.unroute('**/api/v1/youtube/999/**');

    // 3. Open real seeded YouTube record and update Subject/Topic association against real backend
    await page.getByRole('button', { name: /Analyze Another Video/i }).click();
    await page.getByText('Deadlocks Explained').first().click();
    const topicSelect = page.getByLabel('Associate lecture with topic');
    await expect(topicSelect).toBeVisible();

    const [assocResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes('/association') && r.request().method() === 'PUT'),
      topicSelect.selectOption({ label: 'CPU Scheduling' }),
    ]);
    expect(assocResp.status()).toBe(200);
    const assocData = await assocResp.json();
    expect(assocData.subject_id).toBeTruthy();
    expect(assocData.topic_id).toBeTruthy();
    await page.screenshot({ path: screenshotPath('workflow_e_youtube_assoc.png'), fullPage: false });

    // Knowledge Map 3-tier relationships (CPU Scheduling now has the re-associated YouTube lecture!)
    await page.getByRole('button', { name: 'Knowledge Map' }).click();
    await page.getByRole('button', { name: /CPU Scheduling/i }).click();
    await expect(page.getByText(/Structural Relationships/i)).toBeVisible();
    await expect(page.getByText(/Explicit Resource Associations/i)).toBeVisible();
    await expect(page.getByText(/AI-Suggested Concepts/i)).toBeVisible();

    // Analytics API consistency
    const [anResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes('/api/v1/analytics/overview')),
      page.getByRole('button', { name: 'Learning Analytics' }).click(),
    ]);
    expect(anResp.status()).toBe(200);

    // Responsive viewports (1440x900, 1366x768, 768x1024) — 0px overflow
    await page.getByRole('button', { name: 'Dashboard', exact: true }).click();
    for (const vp of [
      { width: 1440, height: 900 },
      { width: 1366, height: 768 },
      { width: 768, height: 1024 },
    ]) {
      await page.setViewportSize(vp);
      const dims = await page.evaluate(() => ({
        sw: document.documentElement.scrollWidth,
        iw: window.innerWidth,
      }));
      expect(dims.sw).toBeLessThanOrEqual(dims.iw);
    }

    expect(consoleErrors).toEqual([]);
  });

  test('Workflow F: School Mode Full 6-View Navigation & English/Tamil Medium Switching', async ({ page }) => {
    const consoleErrors: string[] = [];
    const serverErrors: string[] = [];
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()); });
    page.on('response', (r) => {
      if (r.status() >= 500) serverErrors.push(`${r.status()} ${r.url()}`);
    });

    await signIn(page, SCHOOL_EMAIL, TEST_PASS);

    // 1. School Dashboard
    await expect(page.getByRole('button', { name: 'School Dashboard' })).toBeVisible();
    await expect(page.getByText(/Class 10/i).first()).toBeVisible();

    // 2. Subjects & Chapters (English & Tamil Medium switching)
    await page.getByRole('button', { name: 'Subjects & Chapters' }).click();
    await expect(page.getByText(/Subjects|Samacheer|Chapter/i).first()).toBeVisible();
    const tamilBtn = page.getByRole('button', { name: /Tamil/i }).first();
    if (await tamilBtn.isVisible()) {
      await tamilBtn.click();
    }
    const englishBtn = page.getByRole('button', { name: /English/i }).first();
    if (await englishBtn.isVisible()) {
      await englishBtn.click();
    }
    await page.screenshot({ path: screenshotPath('workflow_f_school_subjects.png'), fullPage: false });

    // 3. Book-Back Practice
    await page.getByRole('button', { name: 'Book-Back Practice' }).click();
    await expect(page.getByText(/Book-Back|Question|Chapter/i).first()).toBeVisible();

    // 4. Important Questions
    await page.getByRole('button', { name: 'Important Questions' }).click();
    await expect(page.getByText(/Important|Public Exam|Marks/i).first()).toBeVisible();

    // 5. Study Planner
    await page.getByRole('button', { name: 'Study Planner' }).click();
    await expect(page.getByText(/Study Planner|Revision|Schedule|Exam/i).first()).toBeVisible();

    // 6. Class 10 Profile + Medium Switching
    await page.getByRole('button', { name: 'Class 10 Profile' }).click();
    await expect(page.getByRole('button', { name: /English Medium/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /Tamil Medium/i })).toBeVisible();
    await page.getByRole('button', { name: /Tamil Medium/i }).click();
    await page.getByRole('button', { name: /English Medium/i }).click();
    await page.screenshot({ path: screenshotPath('workflow_f_school_profile.png'), fullPage: false });

    expect(consoleErrors).toEqual([]);
    expect(serverErrors).toEqual([]);
  });
});
