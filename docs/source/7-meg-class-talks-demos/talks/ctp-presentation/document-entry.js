import { createApp } from 'vue'
import MegFigure from './components/MegFigure.vue'
import SourceEstimates from './components/SourceEstimates.vue'

const components = { MegFigure, SourceEstimates }

document.querySelectorAll('[data-ctp-component]').forEach((element) => {
  const name = element.dataset.ctpComponent
  const component = components[name]

  if (!component) {
    element.textContent = `Unknown presentation component: ${name}`
    return
  }

  let props = {}
  try {
    props = JSON.parse(element.dataset.ctpProps || '{}')
  } catch (error) {
    console.error(`Could not parse properties for ${name}`, error)
  }

  createApp(component, props).mount(element)
})
