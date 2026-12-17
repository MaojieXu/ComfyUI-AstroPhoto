import { app } from 'comfy:app'
import { initializeFrontend } from '@/main'

initializeFrontend(app, new URL(/* @vite-ignore */ './assets/main.css', import.meta.url))
