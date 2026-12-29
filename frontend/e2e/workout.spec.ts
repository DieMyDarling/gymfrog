import {expect, test} from '@playwright/test';

test('preview onboarding, exercise video and session recovery', async ({page, request, baseURL}) => {
  expect(baseURL).toBe('http://127.0.0.1:8128');
  expect(await (await request.get('/fitness/api/v1/config')).json()).toEqual({preview: true});
  await page.route('https://telegram.org/js/telegram-web-app.js', route => route.fulfill({body: ''}));
  await page.goto('/fitness/app/');
  const form = page.getByRole('heading', {name:'Анкета перед первой тренировкой'});
  await expect(form).toBeVisible();
  await page.getByLabel('Рост, см').fill('170');
  await page.getByLabel('Масса тела, кг').fill('65');
  await page.getByLabel('Возраст, лет').fill('29');
  await page.getByLabel('Пол для расчёта калорий').selectOption('unspecified');
  await page.getByRole('button',{name:'Сохранить и продолжить'}).click();
  const workout = page.locator('.training-card').filter({hasText:'Без инвентаря'});
  await expect(workout).toBeVisible();
  await page.screenshot({path:test.info().outputPath('workouts.png')});
  await workout.click();
  await page.getByRole('button',{name:'Начать тренировку',exact:true}).click();
  const start = page.getByRole('button', {name:'Начать упражнение',exact:true});
  await expect(start).toBeEnabled();
  await expect(page.locator('video').first()).toHaveAttribute('src',/ex-11\..+\.mp4/);
  await page.screenshot({path:test.info().outputPath('session.png')});
  await page.reload();
  await page.getByRole('button',{name:/Продолжить тренировку/}).click();
  await expect(start).toBeEnabled();
});
