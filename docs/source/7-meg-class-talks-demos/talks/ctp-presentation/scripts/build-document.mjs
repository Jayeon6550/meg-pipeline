import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import MarkdownIt from 'markdown-it'

const scriptDirectory = path.dirname(fileURLToPath(import.meta.url))
const presentationDirectory = path.resolve(scriptDirectory, '..')
const sourcePath = path.join(presentationDirectory, 'slides.md')
const outputPath = path.resolve(
  presentationDirectory,
  '..',
  '..',
  '_generated',
  'ctp-presentation.html',
)

const markdown = new MarkdownIt({
  html: true,
  linkify: true,
  typographer: false,
})

function stripInitialFrontmatter(source) {
  const lines = source.replace(/\r\n/g, '\n').split('\n')
  if (lines[0]?.trim() !== '---') return lines

  const closingLine = lines.findIndex(
    (line, index) => index > 0 && line.trim() === '---',
  )
  if (closingLine === -1) {
    throw new Error(`Unclosed frontmatter in ${sourcePath}`)
  }
  return lines.slice(closingLine + 1)
}

function splitSlides(lines) {
  const slides = []
  let current = []

  for (let index = 0; index < lines.length; index += 1) {
    if (lines[index].trim() !== '---') {
      current.push(lines[index])
      continue
    }

    if (current.some((line) => line.trim())) slides.push(current.join('\n'))
    current = []

    // Slidev permits a YAML block immediately after a slide separator. It is
    // presentation metadata rather than document content, so skip it.
    if (/^[A-Za-z][\w-]*\s*:/.test(lines[index + 1] || '')) {
      index += 1
      while (index + 1 < lines.length && lines[index + 1].trim() !== '---') {
        index += 1
      }
      if (lines[index + 1]?.trim() === '---') index += 1
    }
  }

  if (current.some((line) => line.trim())) slides.push(current.join('\n'))
  return slides
}

function escapeAttribute(value) {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
}

function componentMount(name, props = {}) {
  return `<div class="ctp-component" data-ctp-component="${name}" data-ctp-props="${escapeAttribute(JSON.stringify(props))}"><p>Loading interactive figure…</p></div>`
}

function parseProps(attributes) {
  const props = {}
  for (const match of attributes.matchAll(/([\w-]+)="([^"]*)"/g)) {
    props[match[1]] = match[2]
  }
  return props
}

function sensorCards() {
  return `
<div class="ctp-sensor-picker" aria-label="MEG sensor technologies">
  <h2>How MEG Sensors Work</h2>
  <p>Two technologies measure the brain's magnetic fields.</p>
  <div class="ctp-sensor-cards">
    <a class="ctp-sensor-card ctp-squid" href="#ctp-slide-6">
      <img src="../ctp-presentation/images/squid-system.png" alt="SQUID-MEG system" loading="lazy">
      <strong>SQUID-MEG</strong>
      <span>Superconducting sensors at 4 K; the conventional gold-standard system.</span>
    </a>
    <a class="ctp-sensor-card ctp-opm" href="#ctp-slide-10">
      <img src="../ctp-presentation/images/opm-system.jpg" alt="OPM-MEG system" loading="lazy">
      <strong>OPM-MEG</strong>
      <span>Rubidium-vapor sensors at room temperature; a next-generation on-scalp system.</span>
    </a>
  </div>
</div>`
}

function prepareSlide(source) {
  let content = source
    .replace(/<style>[\s\S]*?<\/style>/gi, '')
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/^::right::\s*$/gm, '')
    .replace(/<MegSensorDemo\s*\/>/g, sensorCards())
    .replace(/<SourceEstimates\s*\/>/g, componentMount('SourceEstimates'))
    .replace(/<MegFigure\s+([^>]*?)\s*\/>/g, (_, attributes) =>
      componentMount('MegFigure', parseProps(attributes)),
    )
    .replace(/(["'])\/images\//g, '$1../ctp-presentation/images/')

  // Slidev source commonly indents nested raw HTML by four spaces. In plain
  // CommonMark that becomes a code block after blank lines, so remove visual
  // indentation before passing the slide to markdown-it. The deck contains no
  // indented Markdown code blocks; all code-like content is inline.
  content = content.split('\n').map((line) => line.trimStart()).join('\n')

  // markdown-it deliberately leaves Markdown inside raw HTML blocks alone.
  // Slidev permits it, so normalize the two inline constructs used by this
  // deck before rendering the document form.
  content = content
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`\n]+)`/g, '<code>$1</code>')

  return content.trim()
}

const source = fs.readFileSync(sourcePath, 'utf8')
const slides = splitSlides(stripInitialFrontmatter(source))
  .map(prepareSlide)
  .filter(Boolean)

const sections = slides.map((slide, index) => {
  const number = index + 1
  return `
<section class="ctp-slide-section" id="ctp-slide-${number}" aria-label="Presentation section ${number}">
  <div class="ctp-slide-label">Section ${number}</div>
  ${markdown.render(slide)}
</section>`
}).join('\n')

const output = `<!-- Generated from talks/ctp-presentation/slides.md. Do not edit by hand. -->
<link rel="stylesheet" href="../_static/ctp-presentation-document.css">
<link rel="stylesheet" href="../ctp-presentation/document/document.css">
<div class="ctp-document">
${sections}
</div>
<noscript><p>The interactive figures on this page require JavaScript.</p></noscript>
<script type="module" src="../ctp-presentation/document/document.js"></script>
`

fs.mkdirSync(path.dirname(outputPath), { recursive: true })
fs.writeFileSync(outputPath, output, 'utf8')
console.log(`Generated ${path.relative(presentationDirectory, outputPath)} from ${slides.length} slides.`)
