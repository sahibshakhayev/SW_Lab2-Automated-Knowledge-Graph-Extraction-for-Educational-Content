'use client';

import React, { useEffect, useState, Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { BookOpen, CheckCircle2, GraduationCap, ShieldCheck, ExternalLink } from 'lucide-react';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

function LtiEmbedContent() {
  const params = useSearchParams();
  const courseId = params.get('course_id') || '';
  const role = (params.get('role') || 'student') as 'student' | 'lecturer';
  const userName = params.get('user') || 'Moodle Learner';
  const courseCode = params.get('course_code') || 'COURSE';
  const courseTitle = params.get('course_title') || 'Course Knowledge Graph';

  const [graph, setGraph] = useState<any | null>(null);
  const [connectivity, setConnectivity] = useState<any | null>(null);

  useEffect(() => {
    if (!courseId) return;
    Promise.all([
      fetch(`${API_BASE}/courses/${courseId}/graph`).then((r) => (r.ok ? r.json() : null)),
      fetch(`${API_BASE}/courses/${courseId}/connectivity`).then((r) => (r.ok ? r.json() : null)),
    ]).then(([g, c]) => {
      setGraph(g);
      setConnectivity(c);
    });
  }, [courseId]);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Compact Moodle LTI Context Header */}
      <header className="bg-slate-900 border-b border-slate-800 px-5 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="px-2.5 py-1 rounded-md bg-orange-500/15 border border-orange-500/40 text-orange-300 text-xs font-semibold flex items-center gap-1.5">
            <GraduationCap className="w-4 h-4" /> Moodle LTI 1.3
          </span>
          <div>
            <h1 className="text-sm font-bold text-white">
              {courseCode}: {courseTitle}
            </h1>
            <p className="text-[11px] text-slate-400">
              Signed in as <strong className="text-slate-200">{userName}</strong> ({role.toUpperCase()})
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs">
          {graph?.course?.is_verified && (
            <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5" /> Lecturer Verified DAG
            </span>
          )}
          {connectivity && (
            <span className="px-2.5 py-1 rounded-md bg-slate-800 text-slate-300 font-mono text-[11px]">
              {connectivity.total_nodes} Concepts · {connectivity.connected_components} Component(s)
            </span>
          )}
          <Link
            href={`/?course_id=${encodeURIComponent(courseId)}&lti_role=${role}`}
            className="bg-blue-600 hover:bg-blue-500 text-white font-semibold px-3 py-1.5 rounded-lg flex items-center gap-1.5"
          >
            {role === 'lecturer' ? (
              <>
                <ShieldCheck className="w-3.5 h-3.5" /> Open Lecturer Studio
              </>
            ) : (
              <>
                <BookOpen className="w-3.5 h-3.5" /> Launch Interactive Study Graph
              </>
            )}
            <ExternalLink className="w-3 h-3" />
          </Link>
        </div>
      </header>

      {/* Embedded Course Overview & Prerequisite Preview */}
      <main className="flex-1 p-6 max-w-5xl w-full mx-auto space-y-4">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-2">
          <h2 className="text-base font-semibold text-white">
            {role === 'student'
              ? 'Interactive Prerequisite Roadmap & Lecture Slide Explorer'
              : 'Course Knowledge Graph Management (Instructor Mode)'}
          </h2>
          <p className="text-xs text-slate-400">
            {role === 'student'
              ? 'Click any concept in the interactive graph to highlight its required prerequisite chain in topological study order and inspect the exact source lecture slides.'
              : 'Upload additional lecture PDFs to expand the semester graph, inspect multi-PDF connectivity, or apply optional curation refinements.'}
          </p>
        </div>

        {graph?.concepts && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {graph.concepts.slice(0, 9).map((c: any) => (
              <div key={c.concept_id} className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-1">
                <div className="text-xs font-semibold text-blue-300">{c.name}</div>
                <p className="text-[11px] text-slate-400 line-clamp-2">{c.description}</p>
                <div className="text-[10px] font-mono text-slate-500 pt-1">
                  Slides: {(c.source_slides || [1]).join(', ')}
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

export default function LtiPage() {
  return (
    <Suspense fallback={<div className="p-6 text-slate-400 text-sm">Loading Moodle LTI Workspace...</div>}>
      <LtiEmbedContent />
    </Suspense>
  );
}