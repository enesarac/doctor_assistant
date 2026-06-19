---
name: Klinik Risk Asistanı
colors:
  surface: '#f7f9fb'
  surface-dim: '#d8dadc'
  surface-bright: '#f7f9fb'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f2f4f6'
  surface-container: '#eceef0'
  surface-container-high: '#e6e8ea'
  surface-container-highest: '#e0e3e5'
  on-surface: '#191c1e'
  on-surface-variant: '#3e484d'
  inverse-surface: '#2d3133'
  inverse-on-surface: '#eff1f3'
  outline: '#6e797e'
  outline-variant: '#bdc8ce'
  surface-tint: '#006780'
  primary: '#00647c'
  on-primary: '#ffffff'
  primary-container: '#007f9d'
  on-primary-container: '#fafdff'
  inverse-primary: '#6cd3f7'
  secondary: '#505f76'
  on-secondary: '#ffffff'
  secondary-container: '#d0e1fb'
  on-secondary-container: '#54647a'
  tertiary: '#545c72'
  on-tertiary: '#ffffff'
  tertiary-container: '#6c748b'
  on-tertiary-container: '#fefcff'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#b7eaff'
  primary-fixed-dim: '#6cd3f7'
  on-primary-fixed: '#001f28'
  on-primary-fixed-variant: '#004e61'
  secondary-fixed: '#d3e4fe'
  secondary-fixed-dim: '#b7c8e1'
  on-secondary-fixed: '#0b1c30'
  on-secondary-fixed-variant: '#38485d'
  tertiary-fixed: '#dae2fd'
  tertiary-fixed-dim: '#bec6e0'
  on-tertiary-fixed: '#131b2e'
  on-tertiary-fixed-variant: '#3f465c'
  background: '#f7f9fb'
  on-background: '#191c1e'
  surface-variant: '#e0e3e5'
typography:
  display-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Plus Jakarta Sans
    fontSize: 24px
    fontWeight: '700'
    lineHeight: 32px
    letterSpacing: -0.02em
  headline-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
  body-base:
    fontFamily: Plus Jakarta Sans
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  body-sm:
    fontFamily: Plus Jakarta Sans
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  label-uppercase:
    fontFamily: Plus Jakarta Sans
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.05em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  container-max: 1440px
  gutter: 24px
  margin-mobile: 16px
  margin-desktop: 48px
  section-gap: 32px
  component-padding: 24px
---

## Brand & Style

The design system is centered on the concept of "Clinical Clarity." It is a modern, minimalist medical SaaS aesthetic tailored for 2026, prioritizing cognitive ease for healthcare professionals. The target audience consists of doctors and clinicians who require immediate, actionable data without the fatigue of traditional EHR interfaces.

The visual style is a blend of **Minimalism** and **Modern Corporate**, utilizing heavy whitespace and a reduced cognitive load through precise information hierarchy. The emotional response is one of calm, professional reliability and high-tech precision. The interface feels light and breathable, moving away from dense, table-heavy legacy systems toward a modular, card-based ecosystem.

## Colors

The palette is designed to reduce eye strain during long clinical shifts. 

- **Background:** A very light slate (#F8FAFC) provides a cool, sterile but welcoming canvas.
- **Primary:** Medical Cyan (#0891B2) is used for primary actions, progress indicators, and key focus areas, symbolizing modern healthcare.
- **Text:** Slate-900 (#0F172A) is reserved for high-contrast titles and critical data points. Slate-600 (#475569) handles secondary labels and body text.
- **Semantic Risk:** A standard traffic-light system is used for risk assessment: Green (Low), Amber (Medium), and Red (High), ensuring instant recognition of patient status.

## Typography

This design system utilizes **Plus Jakarta Sans** for its soft, approachable, yet highly legible geometric qualities. 

- **Hierarchy:** Headlines use tighter letter-spacing and heavier weights to anchor sections.
- **Readability:** Body text is set with generous line heights to ensure patient notes and lab results are easily scannable.
- **Labels:** Small, all-caps labels are used for metadata and table headers to distinguish them clearly from interactive data points.

## Layout & Spacing

The layout follows a **Fluid Grid** approach with a maximum container width to prevent line lengths from becoming unreadable on ultra-wide monitors.

- **Top Navigation:** A clean, horizontal bar handles global navigation (Hastalar, Analizler, Raporlar) to maximize vertical space for clinical data.
- **Card-Based Architecture:** Information is grouped into modular cards. On desktop, these follow a 12-column grid; on mobile, they stack vertically.
- **Breathable Rhythm:** A base 8px spacing system is used. Large 32px gaps between major sections prevent the "cluttered" feel of traditional medical software.

## Elevation & Depth

Depth is achieved through **Tonal Layers** and **Ambient Shadows** rather than heavy borders.

- **Base Level:** The #F8FAFC background.
- **Card Level:** Pure white (#FFFFFF) surfaces with a 1px micro-border in Slate-100 and a very soft, diffused shadow (0px 4px 20px rgba(0, 0, 0, 0.03)).
- **Interactive Level:** On hover, cards may lift slightly with a more pronounced shadow to indicate interactivity.
- **Modals:** Use a heavy backdrop blur (20px) to maintain clinical focus while providing context of the underlying screen.

## Shapes

The shape language is friendly and modern. A standard **16px (rounded-lg)** corner radius is applied to all primary cards and large containers to soften the professional environment. Smaller elements like buttons and input fields utilize an 8px radius to maintain a sense of precision.

## Components

- **Buttons:** Primary buttons use a solid Cyan-600 fill with white text. Secondary buttons use a Slate-50 background with Slate-600 text.
- **Risk Badges (Chips):** Pilled-shaped indicators. Low risk uses a light green tint with dark green text; High risk uses a soft red tint with bold red text for immediate peripheral recognition.
- **Data Cards:** Every card must have a consistent 24px internal padding. Titles within cards are Slate-900, weight 600.
- **Input Fields:** Minimalist design with a 1px Slate-200 border. On focus, the border transitions to Cyan-600 with a subtle outer glow.
- **Progress Indicators:** Circular gauges or thin horizontal bars using the Primary color to show completion of diagnostic tasks.
- **Empty States:** Use soft-gray illustrations and clear Turkish calls-to-action (e.g., "Yeni Analiz Başlat").