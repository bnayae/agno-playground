import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import starlightLinksValidator from 'starlight-links-validator';

export default defineConfig({
  site: 'https://bnayae.github.io',
  base: '/agno-playground',
  integrations: [
    starlight({
      title: 'Agno Playground',
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/bnayae/agno-playground' }],
      plugins: [starlightLinksValidator()],
      sidebar: [
        { label: 'Start here', items: ['start/what-agno-gives-you', 'start/the-whole-run', 'start/setup', 'start/how-to-use-this-site'] },
        { label: 'Lessons', items: [{ autogenerate: { directory: 'lessons' } }] },
        { label: 'Concepts', items: ['concepts/the-model', 'concepts/path-of-a-run', 'concepts/agents-and-tools', 'concepts/structured-output', 'concepts/team-modes', 'concepts/workflows', 'concepts/knowledge-and-recall', 'concepts/human-in-the-loop', 'concepts/guardrails', 'concepts/evals', 'concepts/tracing', 'concepts/system-1-and-2', 'concepts/why-local-models'] },
        { label: 'How-to', items: ['how-to/deploy-your-own-agent', 'how-to/switch-a-model', 'how-to/compare-team-modes', 'how-to/connect-the-control-plane', 'how-to/turn-on-auth', 'how-to/switch-feedback-mode', 'how-to/run-on-a-small-machine', 'how-to/take-the-demo-down'] },
        { label: 'Reference', items: ['reference/glossary', { label: 'Decisions (ADRs)', items: [{ autogenerate: { directory: 'reference/decisions' } }] }, 'reference/make-targets', 'reference/endpoints', 'reference/agno-facts', 'reference/sample-code-map', 'reference/troubleshooting'] },
      ],
    }),
  ],
});
