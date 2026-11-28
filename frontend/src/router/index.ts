import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import BoardReviewView from '@/views/BoardReviewView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/board_review', name: 'board-review', component: BoardReviewView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
