
"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowRight,
  BookOpen,
  Check,
  Globe2,
  Landmark,
  Languages,
  LibraryBig,
  Menu,
  ScrollText,
  Search,
  ShieldCheck,
  Sparkles,
  X,
  Clock3,
  Network,
  Feather,
} from "lucide-react";

import {
  api,
  type ApiDocument,
  type ApiHealth,
} from "@/lib/api";

const languages = [
  {
    name: "Sanskrit",
    native: "संस्कृतम्",
    description: "Classical texts, philosophical traditions and ancient knowledge.",
  },
  {
    name: "Marathi",
    native: "मराठी",
    description: "Regional chronicles, literature and cultural records.",
  },
  {
    name: "Persian",
    native: "فارسی",
    description: "Court histories, manuscripts and historical accounts.",
  },
  {
    name: "Other traditions",
    native: "भारतीय भाषा",
    description: "Discover historical knowledge across the subcontinent.",
  },
];

const features = [
  {
    number: "01",
    icon: Search,
    title: "Cross-lingual discovery",
    description:
      "Search historical knowledge across different languages and scripts. Discover related information even when sources use different linguistic traditions.",
  },
  {
    number: "02",
    icon: ScrollText,
    title: "Evidence-based answers",
    description:
      "Explore answers grounded in historical documents. Trace interpretations back to the original sources.",
  },
  {
    number: "03",
    icon: Network,
    title: "Connect historical ideas",
    description:
      "Find relationships between people, places, events and ideas across different periods and traditions.",
  },
  {
    number: "04",
    icon: Languages,
    title: "Preserve original context",
    description:
      "Explore historical material while keeping its original language and cultural context in view.",
  },
  {
    number: "05",
    icon: LibraryBig,
    title: "Digital archive",
    description:
      "Bring historical documents into one searchable research environment.",
  },
  {
    number: "06",
    icon: ShieldCheck,
    title: "Transparent research",
    description:
      "Inspect the supporting documents and evaluate the evidence behind historical interpretations.",
  },
];

const periods = [
  {
    date: "Ancient India",
    subtitle: "Early civilizations and classical traditions",
    description:
      "Explore early knowledge systems, philosophical works, inscriptions and literary traditions.",
  },
  {
    date: "Early Medieval India",
    subtitle: "Regional kingdoms and cultural exchange",
    description:
      "Study changing political landscapes, regional literature and evolving cultural identities.",
  },
  {
    date: "Late Medieval India",
    subtitle: "Empires, courts and intellectual traditions",
    description:
      "Discover chronicles, Persian historical accounts and interactions between traditions.",
  },
  {
    date: "Modern India",
    subtitle: "Colonial records and modern historical narratives",
    description:
      "Investigate changing historical perspectives and documentary records.",
  },
];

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

    Promise.all([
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
              : "Unable to connect to the archive."
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, []);

  const readyDocuments = documents.filter(
    (document) => document.status === "indexed"
  );

  const languageCount = new Set(
    readyDocuments
      .map((document) => document.language)
      .filter((language) => language && language !== "unknown")
  ).size;

  const closeMenu = () => setMenuOpen(false);

  return (
    <main className="heritage-site">

      {/* NAVIGATION */}

      <nav className="heritage-nav">
        <Link href="/" className="heritage-brand">
          <span className="brand-symbol">
            <BookOpen size={25} />
          </span>
          <span>
            <strong>ITIHASA <em>AI</em></strong>
            <small>HISTORY • KNOWLEDGE • DISCOVERY</small>
          </span>
        </Link>

        <div className={`heritage-links ${menuOpen ? "active" : ""}`}>
          <a href="#about" onClick={closeMenu}>Our Vision</a>
          <a href="#collections" onClick={closeMenu}>Collections</a>
          <a href="#features" onClick={closeMenu}>Explore</a>
          <a href="#timeline" onClick={closeMenu}>History</a>

          <Link href="/auth/sign-in" onClick={closeMenu}>
            Sign In
          </Link>

          <Link
            href="/auth/sign-up"
            className="heritage-nav-cta"
            onClick={closeMenu}
          >
            Enter the Archive <ArrowRight size={16} />
          </Link>
        </div>

        <button
          className="heritage-menu-button"
          onClick={() => setMenuOpen(!menuOpen)}
          aria-label="Toggle navigation"
          aria-expanded={menuOpen}
          type="button"
        >
          {menuOpen ? <X /> : <Menu />}
        </button>
      </nav>


      {/* HERO */}

      <section className="heritage-hero">

        <div className="hero-overlay"></div>

        <div className="hero-content">

          <div className="heritage-eyebrow">
            <span></span>
            A DIGITAL JOURNEY THROUGH INDIA'S PAST
            <span></span>
          </div>

          <h1>
            Every Manuscript
            <br />
            Holds a <em>Story.</em>
            <br />
            Every Story
            <br />
            Deserves to Be <em>Found.</em>
          </h1>

          <p className="hero-description">
            Discover India's historical knowledge through the
            languages, manuscripts and stories that shaped
            our civilization. One intelligent archive.
            Countless connections.
          </p>

          <div className="hero-buttons">
            <Link href="/workspace" className="gold-button">
              Begin Your Journey
              <ArrowRight size={18} />
            </Link>

            <a href="#about" className="outline-button">
              Discover Our Vision
            </a>
          </div>

          <div className="hero-note">
            <span><Check size={15} /> Historical document discovery</span>
            <span><Check size={15} /> Multilingual research</span>
            <span><Check size={15} /> Evidence-grounded exploration</span>
          </div>

        </div>

        <div className="hero-art">

          <div className="manuscript-frame">
            <div className="manuscript-top">
              <span>THE ARCHIVE OF KNOWLEDGE</span>
              <span>EST. IN HISTORY</span>
            </div>

            <div className="manuscript-decoration">
              <div className="ornament">❧</div>
              <div className="manuscript-rule"></div>

              <div className="sanskrit-title">
                इतिहास
              </div>

              <p>THE STORIES OF OUR PAST</p>

              <div className="manuscript-lines">
                <i></i>
                <i></i>
                <i></i>
                <i></i>
                <i></i>
              </div>

              <div className="ornament bottom-ornament">❧</div>
            </div>

            <div className="manuscript-bottom">
              <span>ज्ञान • इतिहास • संस्कृति</span>
              <span>VOLUME I</span>
            </div>
          </div>

          <div className="floating-seal">
            <BookOpen size={24} />
            <span>KNOWLEDGE<br />WITHOUT BORDERS</span>
          </div>

          <div className="hero-caption">
            PRESERVING THE PAST. DISCOVERING CONNECTIONS.
          </div>

        </div>

        <div className="hero-bottom">
          <span>01 / THE BEGINNING</span>
          <a href="#about">SCROLL TO EXPLORE ↓</a>
          <span>AN ARCHIVE FOR THE CURIOUS</span>
        </div>

      </section>


      {/* ARCHIVE STATUS */}

      <section className="archive-stats">

        <div className="stats-intro">
          <span className="section-kicker">THE LIVING ARCHIVE</span>
          <h2>History, within reach.</h2>
        </div>

        <div className="stat-item">
          <BookOpen />
          <strong>
            {loading ? "..." : readyDocuments.length.toLocaleString()}
          </strong>
          <span>Indexed Documents</span>
        </div>

        <div className="stat-item">
          <Languages />
          <strong>
            {loading ? "..." : languageCount.toLocaleString()}
          </strong>
          <span>Identified Languages</span>
        </div>

        <div className="stat-item">
          <Network />
          <strong>
            {loading ? "..." : health
              ? health.sparse_docs.toLocaleString()
              : "—"}
          </strong>
          <span>Indexed Passages</span>
        </div>

        <div className="archive-status">
          <span className={`status-dot ${error ? "offline" : ""}`}></span>
          <div>
            <strong>
              {loading ? "Connecting" : error ? "Offline" : "Archive Connected"}
            </strong>
            <small>
              {loading
                ? "Checking backend..."
                : error
                  ? "Backend connection unavailable"
                  : "Live archive status"}
            </small>
          </div>
        </div>

      </section>


      {/* ABOUT */}

      <section className="about-section" id="about">

        <div className="about-image">
          <div className="about-image-inner">
            <div className="about-image-label">
              <span>THE ART OF REMEMBERING</span>
              <span>INDIAN HERITAGE</span>
            </div>
            <div className="about-image-center">
              <Landmark size={76} strokeWidth={1} />
              <h3>इतिहास</h3>
              <p>THE MEMORY OF A CIVILIZATION</p>
            </div>
            <div className="about-image-footer">
              KNOWLEDGE PASSED THROUGH GENERATIONS
            </div>
          </div>
        </div>

        <div className="about-copy">
          <span className="section-kicker">01 — OUR VISION</span>

          <h2>
            The past is not
            <br />
            forgotten. It is
            <br />
            <em>waiting to be explored.</em>
          </h2>

          <p>
            India's history lives across an extraordinary collection
            of manuscripts, chronicles, inscriptions and literary
            traditions. Yet this knowledge often remains scattered
            across languages, archives and different forms of
            historical documentation.
          </p>

          <p>
            Itihasa AI is designed to bring these voices closer
            together through artificial intelligence and multilingual
            historical research.
          </p>

          <p>
            Our vision is to make historical knowledge more
            discoverable, understandable and connected, while
            respecting the original sources that preserve it.
          </p>

          <Link href="/workspace" className="text-link">
            Explore the research workspace
            <ArrowRight size={17} />
          </Link>
        </div>

      </section>


      {/* LANGUAGES */}

      <section className="collections-section" id="collections">

        <div className="section-heading">
          <span className="section-kicker">02 — MANY LANGUAGES, ONE HERITAGE</span>
          <h2>
            Discover history in
            <br />
            <em>its own language.</em>
          </h2>
          <p>
            Explore historical knowledge across linguistic traditions
            without losing sight of the original context.
          </p>
        </div>

        <div className="language-grid">
          {languages.map((language, index) => (
            <article className="language-card" key={language.name}>
              <span className="language-index">0{index + 1}</span>
              <div className="language-symbol">
                <Languages size={23} />
              </div>
              <div className="native-script">{language.native}</div>
              <h3>{language.name}</h3>
              <p>{language.description}</p>
              <Link href="/workspace">
                Explore archive <ArrowRight size={15} />
              </Link>
            </article>
          ))}
        </div>

      </section>


      {/* FEATURES */}

      <section className="features-section" id="features">

        <div className="features-heading">
          <span className="section-kicker">03 — THE RESEARCH EXPERIENCE</span>
          <h2>
            Ancient wisdom.
            <br />
            <em>Intelligent discovery.</em>
          </h2>
          <p>
            More than searching. A new way to explore, understand
            and connect historical information.
          </p>
        </div>

        <div className="features-grid">
          {features.map((feature) => {
            const Icon = feature.icon;

            return (
              <article className="feature-card" key={feature.number}>
                <div className="feature-card-top">
                  <span>{feature.number}</span>
                  <Icon size={27} strokeWidth={1.4} />
                </div>
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
              </article>
            );
          })}
        </div>

      </section>


      {/* HOW IT WORKS */}

      <section className="process-section">

        <div className="process-heading">
          <span className="section-kicker">04 — HOW IT WORKS</span>
          <h2>
            From ancient records
            <br />
            to <em>new discoveries.</em>
          </h2>
        </div>

        <div className="process-grid">

          <article>
            <span className="process-number">01</span>
            <Feather size={30} />
            <h3>Discover</h3>
            <p>
              Begin with a historical question or explore
              the documents available in the digital archive.
            </p>
          </article>

          <article>
            <span className="process-number">02</span>
            <Languages size={30} />
            <h3>Understand</h3>
            <p>
              Search and interpret historical knowledge
              across supported languages and scripts.
            </p>
          </article>

          <article>
            <span className="process-number">03</span>
            <Network size={30} />
            <h3>Connect</h3>
            <p>
              Explore related ideas, compare historical
              accounts and discover meaningful connections.
            </p>
          </article>

          <article>
            <span className="process-number">04</span>
            <ShieldCheck size={30} />
            <h3>Verify</h3>
            <p>
              Return to the supporting documents and
              examine the evidence behind your findings.
            </p>
          </article>

        </div>

      </section>


      {/* TIMELINE */}

      <section className="timeline-section" id="timeline">

        <div className="timeline-heading">
          <span className="section-kicker">05 — THROUGH THE AGES</span>
          <h2>
            A civilization of
            <br />
            <em>countless stories.</em>
          </h2>
          <p>
            Explore broad historical periods as starting points
            for your research. Historical interpretations and
            period boundaries may vary.
          </p>
        </div>

        <div className="timeline-list">
          {periods.map((period, index) => (
            <article className="timeline-item" key={period.date}>
              <div className="timeline-marker">
                <span>0{index + 1}</span>
              </div>

              <div className="timeline-content">
                <span>{period.subtitle}</span>
                <h3>{period.date}</h3>
                <p>{period.description}</p>
              </div>

              <Clock3 size={22} />
            </article>
          ))}
        </div>

      </section>


      {/* FINAL CTA */}

      <section className="final-cta">

        <div className="cta-decoration">❧</div>

        <span className="section-kicker">YOUR JOURNEY STARTS HERE</span>

        <h2>
          The past has
          <br />
          more to <em>tell.</em>
        </h2>

        <p>
          Ask questions. Discover documents. Follow the stories
          that connect India's many historical traditions.
        </p>

        <Link href="/workspace" className="gold-button">
          Enter the Archive <ArrowRight size={18} />
        </Link>

        <span className="cta-bottom">
          ITIHASA AI • A NEW LENS ON THE PAST
        </span>

      </section>


      {/* FOOTER */}

      <footer className="heritage-footer">

        <div className="footer-main">
          <div className="footer-brand">
            <BookOpen size={30} />
            <h3>ITIHASA <em>AI</em></h3>
            <p>
              Connecting historical knowledge
              across languages, time and traditions.
            </p>
          </div>

          <div className="footer-column">
            <h4>DISCOVER</h4>
            <a href="#about">Our Vision</a>
            <a href="#collections">Languages</a>
            <a href="#features">Research Features</a>
            <a href="#timeline">Historical Timeline</a>
          </div>

          <div className="footer-column">
            <h4>RESEARCH</h4>
            <Link href="/workspace">Workspace</Link>
            <Link href="/auth/sign-in">Sign In</Link>
            <Link href="/auth/sign-up">Create Account</Link>
          </div>

          <div className="footer-column">
            <h4>OUR PURPOSE</h4>
            <span>Historical Discovery</span>
            <span>Multilingual Research</span>
            <span>Digital Preservation</span>
            <span>Knowledge Connections</span>
          </div>
        </div>

        <div className="footer-bottom">
          <span>© {new Date().getFullYear()} ITIHASA AI. ALL RIGHTS RESERVED.</span>
          <span>HISTORY • KNOWLEDGE • DISCOVERY</span>
          <a href="#">BACK TO TOP ↑</a>
        </div>

      </footer>

    </main>
  );
}
