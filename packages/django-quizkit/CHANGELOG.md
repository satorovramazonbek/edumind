# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalash: [SemVer](https://semver.org/).

## [0.2.0] - 2026-12-10
### Added
- Modellar: `Question`, `Choice`, `Quiz`, `QuizQuestion`, `QuizRule`, `Attempt`, `Answer`.
  Loyihaga bog'lanish faqat `AUTH_USER_MODEL` va `GenericForeignKey` (`context`, `topic`) orqali.
- Baholash strategiyalari (Strategy + Factory): `AllOrNothing`, `PartialCredit`, `NegativeMarking`;
  `register_scoring` bilan yangi usul qo'shish.
- `selectors`: qo'lda va qoida bo'yicha tasodifiy tanlash, savol/variantlarni aralashtirish,
  e'lon qilishdan oldingi tekshiruv.
- `services`: `set_manual_questions`, `publish_quiz`, `preview_questions`, `create_attempt`, `grade_attempt`.
- Signallar (Observer): `quiz_published`, `attempt_graded`.
- Admin, mustaqil view'lar (`quiz_list`, `quiz_detail`) va qayta yoziladigan shablonlar.
- `example_project/` — paketni EduMind'siz ko'rsatuvchi "haydovchilik testi" loyihasi.

## [0.1.0] - 2026-12-10
### Added
- Paket skeleti: `pyproject.toml`, README, `AppConfig`.
- `quizkit.conf.quizkit_settings` — `QUIZKIT = {...}` sozlamalari va standart qiymatlar.
