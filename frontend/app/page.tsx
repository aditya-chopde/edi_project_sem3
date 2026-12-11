"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowRight,
  BookOpen,
  Check,
  Clock,
  Feather,
  FileText,
  Landmark,
  Languages,
  Library,
  Menu,
  Network,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import { ThemeToggle } from "@/components/theme-toggle";
import { api, type ApiDocument, type ApiHealth } from "@/lib/api";

const languageCollections = [
  {
    number: "01",
    native: "संस्कृतम्",
    title: "Sanskrit",
    description:
      "Classical texts, philosophical traditions, and ancient knowledge across epics and commentary.",
  },
  {
    number: "02",
    native: "मराठी",
    title: "Marathi",
    description:
      "Regional chronicles, historical literature, and cultural records of the Deccan.",
  },
  {
    number: "03",
    native: "فارسی",
    title: "Persian",
    description:
      "Court histories, manuscripts, administrative records, and archival accounts.",
  },
  {
    number: "04",
    native: "भारतीय भाषा",
    title: "Other traditions",
    description:
      "Discover connected historical knowledge across scripts and traditions of the subcontinent.",
  },
];

const experienceItems = [
  {
    number: "01",
    title: "Cross-lingual discovery",
    description:
      "Search historical knowledge across different languages and scripts. Discover related passages even when sources use different linguistic traditions.",
    icon: Search,
  },
  {
    number: "02",
    title: "Evidence-based answers",
    description:
      "Explore answers grounded in historical documents. Trace interpretations directly back to the original retrieved passages.",
    icon: FileText,
  },
  {
    number: "03",
    title: "Connect historical ideas",
    description:
      "Find relationships between people, places, events, and ideas across different periods and literary traditions.",
    icon: Network,
  },
  {
    number: "04",
    title: "Preserve original context",
    description:
      "Explore historical material while keeping its original language, script, and page-level provenance in view.",
    icon: Languages,
  },
  {
    number: "05",
    title: "Digital archive",
    description:
      "Bring uploaded PDFs, scans, and historical manuscripts together into one searchable hybrid-retrieval environment.",
    icon: Library,
  },
  {
    number: "06",
    title: "Transparent research",
    description:
      "Inspect the supporting documents, excerpts, and citations behind every historical explanation.",
    icon: ShieldCheck,
  },
];

const workflowSteps = [
  {
    number: "01",
    title: "Discover",
    description:
      "Begin with a historical question or upload primary documents into the digital archive.",
    icon: Feather,
  },
  {
    number: "02",
    title: "Understand",
    description:
      "Search and interpret historical knowledge across supported languages and scripts.",
    icon: Languages,
  },
  {
    number: "03",
    title: "Connect",
    description:
      "Explore related passages, compare historical accounts, and uncover cross-corpus connections.",
    icon: Network,
  },
  {
    number: "04",
    title: "Verify",
    description:
      "Return to the supporting source cards and examine the page-level evidence behind your findings.",
    icon: ShieldCheck,
  },
];

const timelineEras = [
  {
    number: "01",
    kicker: "EARLY CIVILIZATIONS AND CLASSICAL TRADITIONS",
    title: "Ancient India",
    description:
      "Explore early knowledge systems, Vedic and epic literature, inscriptions, and philosophical works.",
  },
  {
    number: "02",
    kicker: "REGIONAL KINGDOMS AND CULTURAL EXCHANGE",
    title: "Early Medieval India",
    description:
      "Study changing political landscapes, regional literature, and evolving scholarly traditions.",
  },
  {
    number: "03",
    kicker: "EMPIRES, COURTS AND INTELLECTUAL TRADITIONS",
    title: "Late Medieval India",
    description:
      "Discover chronicles, court accounts, and dialogues across linguistic and regional boundaries.",
  },
  {
    number: "04",
    kicker: "COLONIAL RECORDS AND MODERN HISTORICAL NARRATIVES",
    title: "Modern India",
    description:
      "Investigate changing historical perspectives, archival reports, and documentary records.",
  },
];

export default function LandingPage() {
  const [health, setHealth] = useState<ApiHealth | null>(null);
  const [documents, setDocuments] = useState<ApiDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      api.health(controller.signal),
      api.listDocuments(controller.signal),
    ])
      .then(([apiHealth, apiDocuments]) => {
        setHealth(apiHealth);
        setDocuments(apiDocuments);
      })
      .catch((requestError: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            requestError instanceof Error
              ? requestError.message
              : "Backend connection unavailable",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, []);

  const readyDocuments = documents.filter(
    (document) => document.status === "indexed",
  );
  const languages = [
    ...new Set(readyDocuments.map((document) => document.language)),
  ].filter((language) => language && language !== "unknown");

  return (
    <div id="top" className="landing-shell">
      {/* Top Navigation */}
      <header className="landing-nav-wrap">
        <nav className="landing-nav" aria-label="Primary navigation">
          <Link href="/" className="brand">
            <span className="brand-mark">
              <BookOpen />
            </span>
            <span className="brand-text">
              <span className="brand-title">
                ITIHASA <em>AI</em>
              </span>
              <span className="brand-subtitle">
                HISTORY · KNOWLEDGE · DISCOVERY
              </span>
            </span>
          </Link>

          <div className="landing-nav-actions">
            <div className={`landing-links ${menuOpen ? "is-open" : ""}`}>
              <a href="#vision" onClick={() => setMenuOpen(false)}>
                Our Vision
              </a>
              <a href="#collections" onClick={() => setMenuOpen(false)}>
                Collections
              </a>
              <a href="#explore" onClick={() => setMenuOpen(false)}>
                Explore
              </a>
              <a href="#history" onClick={() => setMenuOpen(false)}>
                History
              </a>
              <Link href="/auth/sign-in" onClick={() => setMenuOpen(false)}>
                Sign In
              </Link>
              <Link
                href="/workspace"
                className="nav-cta"
                onClick={() => setMenuOpen(false)}
              >
                Enter the Archive <ArrowRight />
              </Link>
            </div>
            <ThemeToggle />
            <button
              aria-expanded={menuOpen}
              aria-label={menuOpen ? "Close menu" : "Open menu"}
              className="landing-menu"
              onClick={() => setMenuOpen((open) => !open)}
              type="button"
            >
              {menuOpen ? <X size={17} /> : <Menu size={17} />}
            </button>
          </div>
        </nav>
      </header>

      <main>
        {/* Band 1: Forest Green Hero */}
        <section className="hero-band">
          <div className="hero-section">
            <div className="hero-copy">
              <span className="hero-eyebrow">
                A DIGITAL JOURNEY THROUGH INDIA&apos;S PAST
              </span>
              <h1>
                Every Manuscript
                <br />
                Holds a <em>Story.</em>
                <br />
                Every Story
                <br />
                Deserves to Be <em>Found.</em>
              </h1>
              <p className="hero-lede">
                Discover India&apos;s historical knowledge through the languages,
                manuscripts, and stories that shaped our civilization. One
                intelligent archive. Countless connections.
              </p>
              <div className="hero-actions">
                <Link href="/workspace" className="primary-cta">
                  Begin Your Journey <ArrowRight />
                </Link>
                <a href="#vision" className="secondary-cta">
                  Discover Our Vision
                </a>
              </div>
              <div className="hero-proof">
                <span>
                  <Check /> Historical document discovery
                </span>
                <span>
                  <Check /> Multilingual research
                </span>
                <span>
                  <Check /> Evidence-grounded exploration
                </span>
              </div>
            </div>

            <div className="manuscript-stage">
              <div className="manuscript-card">
                <div className="manuscript-frame">
                  <div className="manuscript-meta">
                    <span>THE ARCHIVE OF KNOWLEDGE</span>
                    <span>EST. IN HISTORY</span>
                  </div>
                  <div className="manuscript-center">
                    <span className="manuscript-ornament" aria-hidden="true">
                      ❦
                    </span>
                    <div className="manuscript-devanagari" lang="sa">
                      इतिहास
                    </div>
                    <div className="manuscript-sub">
                      THE STORIES OF OUR PAST
                    </div>
                    <div className="manuscript-rules" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </div>
                    <span className="manuscript-ornament" aria-hidden="true">
                      ❦
                    </span>
                  </div>
                  <div className="manuscript-meta">
                    <span lang="sa">ज्ञान · इतिहास · संस्कृति</span>
                    <span>VOLUME I</span>
                  </div>
                </div>

                <div className="manuscript-badge">
                  <BookOpen />
                  <span>
                    KNOWLEDGE
                    <br />
                    WITHOUT BORDERS
                  </span>
                </div>
              </div>
              <span className="manuscript-caption">
                PRESERVING THE PAST. DISCOVERING CONNECTIONS.
              </span>
            </div>
          </div>

          <div className="hero-bottom-bar">
            <span>01 / THE BEGINNING</span>
            <a href="#living-archive">
              SCROLL TO EXPLORE <ArrowDown size={11} style={{ display: "inline", verticalAlign: "middle" }} />
            </a>
            <span>AN ARCHIVE FOR THE CURIOUS</span>
          </div>
        </section>

        {/* Band 2: Living Archive Stats Strip */}
        <section id="living-archive" className="living-archive-band">
          <div className="living-archive-inner">
            <div className="living-archive-lead">
              <span className="section-kicker">THE LIVING ARCHIVE</span>
              <h2>History, within reach.</h2>
            </div>

            <div className="archive-stat">
              <BookOpen />
              <strong>
                {loading ? "…" : readyDocuments.length.toLocaleString()}
              </strong>
              <span>Indexed Documents</span>
            </div>

            <div className="archive-stat">
              <Languages />
              <strong>{loading ? "…" : languages.length.toLocaleString()}</strong>
              <span>Identified Languages</span>
            </div>

            <div className="archive-stat">
              <Network />
              <strong>
                {loading
                  ? "…"
                  : health
                    ? health.sparse_docs.toLocaleString()
                    : "—"}
              </strong>
              <span>Indexed Passages</span>
            </div>

            <div className="archive-status-cell">
              <span
                className={`archive-status-dot ${
                  loading ? "is-loading" : error ? "is-offline" : ""
                }`}
              />
              <div>
                <strong>
                  {loading ? "Connecting" : error ? "Offline" : "Connected"}
                </strong>
                <span>
                  {loading
                    ? "Checking live API…"
                    : error
                      ? "Backend connection unavailable"
                      : health
                        ? `${health.dense_vectors.toLocaleString()} dense vectors ready`
                        : "Archive online"}
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Band 3: Our Vision */}
        <section id="vision" className="editorial-section vision-band">
          <div className="vision-grid">
            <div className="heritage-frame-outer">
              <div className="heritage-card">
                <div className="heritage-card-meta">
                  <span>THE ART OF REMEMBERING</span>
                  <span>INDIAN HERITAGE</span>
                </div>
                <div className="heritage-card-center">
                  <Landmark />
                  <div className="heritage-word" lang="sa">
                    इतिहास
                  </div>
                  <small>THE MEMORY OF A CIVILIZATION</small>
                </div>
                <div className="heritage-card-foot">
                  KNOWLEDGE PASSED THROUGH GENERATIONS
                </div>
              </div>
            </div>

            <div className="vision-copy">
              <span className="section-kicker">01 — OUR VISION</span>
              <h2>
                The past is not forgotten. It is{" "}
                <em>waiting to be explored.</em>
              </h2>
              <p>
                India&apos;s history lives across an extraordinary collection of
                manuscripts, chronicles, inscriptions, and literary traditions.
                Yet this knowledge often remains scattered across languages,
                archives, and different forms of historical documentation.
              </p>
              <p>
                Itihasa AI is designed to bring these voices closer together
                through artificial intelligence and multilingual historical
                research.
              </p>
              <p>
                Our vision is to make historical knowledge more discoverable,
                understandable, and connected, while respecting the original
                sources that preserve it.
              </p>
              <Link href="/workspace" className="editorial-link">
                Explore the research workspace <ArrowRight />
              </Link>
            </div>
          </div>
        </section>

        {/* Band 4: Many Languages, One Heritage */}
        <section id="collections" className="editorial-section sand-band">
          <div className="editorial-inner">
            <div className="editorial-head">
              <span className="section-kicker">
                02 — MANY LANGUAGES, ONE HERITAGE
              </span>
              <h2>
                Discover history in <em>its own language.</em>
              </h2>
              <p>
                Explore historical knowledge across linguistic traditions
                without losing sight of the original context.
              </p>
            </div>

            <div className="language-cards-grid">
              {languageCollections.map((item) => (
                <article className="language-card" key={item.number}>
                  <div className="language-card-top">
                    <Languages />
                    <span>{item.number}</span>
                  </div>
                  <div className="language-native">{item.native}</div>
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                  <Link href="/workspace">
                    Explore archive <ArrowRight />
                  </Link>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Band 5: The Research Experience */}
        <section id="explore" className="editorial-section forest-band">
          <div className="editorial-inner">
            <div className="editorial-head">
              <span className="section-kicker">
                03 — THE RESEARCH EXPERIENCE
              </span>
              <h2>
                Ancient wisdom. <em>Intelligent discovery.</em>
              </h2>
              <p>
                More than searching. A new way to explore, understand, and
                connect historical information.
              </p>
            </div>

            <div className="experience-grid">
              {experienceItems.map((item) => {
                const Icon = item.icon;
                return (
                  <article className="experience-cell" key={item.number}>
                    <div className="experience-cell-top">
                      <span>{item.number}</span>
                      <Icon />
                    </div>
                    <h3>{item.title}</h3>
                    <p>{item.description}</p>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        {/* Band 6: How It Works */}
        <section className="editorial-section cream-band">
          <div className="editorial-inner">
            <div className="editorial-head">
              <span className="section-kicker">04 — HOW IT WORKS</span>
              <h2>
                From ancient records to <em>new discoveries.</em>
              </h2>
            </div>

            <div className="how-grid">
              {workflowSteps.map((step) => {
                const Icon = step.icon;
                return (
                  <article className="how-step" key={step.number}>
                    <div className="how-step-top">
                      <Icon />
                      <span>{step.number}</span>
                    </div>
                    <h3>{step.title}</h3>
                    <p>{step.description}</p>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        {/* Band 7: Through the Ages Timeline */}
        <section id="history" className="editorial-section sand-band">
          <div className="editorial-inner">
            <div className="editorial-head">
              <span className="section-kicker">05 — THROUGH THE AGES</span>
              <h2>
                A civilization of <em>countless stories.</em>
              </h2>
              <p>
                Explore broad historical periods as starting points for your
                research. Historical interpretations and period boundaries may
                vary.
              </p>
            </div>

            <div className="timeline-list">
              {timelineEras.map((era) => (
                <article className="timeline-item" key={era.number}>
                  <div className="timeline-node">{era.number}</div>
                  <div className="timeline-content">
                    <div className="timeline-content-head">
                      <span className="section-kicker">{era.kicker}</span>
                      <Clock />
                    </div>
                    <h3>{era.title}</h3>
                    <p>{era.description}</p>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Band 8: Closing CTA */}
        <section className="closing-cta-band">
          <span className="section-kicker">YOUR JOURNEY STARTS HERE</span>
          <h2>
            The past has
            <br />
            more to <em>tell.</em>
          </h2>
          <p>
            Ask questions. Discover documents. Follow the stories that connect
            India&apos;s many historical traditions.
          </p>
          <Link href="/workspace" className="primary-cta">
            Enter the Archive <ArrowRight />
          </Link>
          <span className="closing-cta-note">
            ITIHASA AI · A NEW LENS ON THE PAST
          </span>
        </section>
      </main>

      {/* Footer */}
      <footer className="landing-footer-band">
        <div className="landing-footer-inner">
          <div className="landing-footer-grid">
            <div className="footer-brand-block">
              <Link
                href="/"
                className="brand"
                style={{ color: "#f6f1e6" }}
              >
                <span
                  className="brand-mark"
                  style={{
                    background: "rgba(200, 155, 84, 0.14)",
                    borderColor: "rgba(200, 155, 84, 0.45)",
                    color: "#c89b54",
                  }}
                >
                  <BookOpen />
                </span>
                <span className="brand-text">
                  <span className="brand-title">
                    ITIHASA <em>AI</em>
                  </span>
                </span>
              </Link>
              <p>
                Connecting historical knowledge across languages, time, and
                traditions.
              </p>
            </div>

            <div className="footer-col">
              <h4>DISCOVER</h4>
              <ul>
                <li>
                  <a href="#vision">Our Vision</a>
                </li>
                <li>
                  <a href="#collections">Languages</a>
                </li>
                <li>
                  <a href="#explore">Research Features</a>
                </li>
                <li>
                  <a href="#history">Historical Timeline</a>
                </li>
              </ul>
            </div>

            <div className="footer-col">
              <h4>RESEARCH</h4>
              <ul>
                <li>
                  <Link href="/workspace">Workspace</Link>
                </li>
                <li>
                  <Link href="/auth/sign-in">Sign In</Link>
                </li>
                <li>
                  <Link href="/auth/sign-up">Create Account</Link>
                </li>
              </ul>
            </div>

            <div className="footer-col">
              <h4>OUR PURPOSE</h4>
              <ul>
                <li>
                  <span>Historical Discovery</span>
                </li>
                <li>
                  <span>Multilingual Research</span>
                </li>
                <li>
                  <span>Digital Preservation</span>
                </li>
                <li>
                  <span>Knowledge Connections</span>
                </li>
              </ul>
            </div>
          </div>

          <div className="landing-footer-bottom">
            <span>© 2026 ITIHASA AI · ALL RIGHTS RESERVED</span>
            <span>HISTORY · KNOWLEDGE · DISCOVERY</span>
            <a href="#top">BACK TO TOP ↑</a>
          </div>
        </div>
      </footer>
    </div>
  );
}
