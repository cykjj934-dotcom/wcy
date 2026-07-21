// 全局声明：本项目前端是无构建步骤的原生 JS，所有脚本共享一个全局作用域。
// TypeScript 的 checkJs 默认不知道 vendor 库与跨文件全局的存在，这里补齐，
// 避免把"本来就正常工作的代码"报成类型错误、淹没真正的问题。

declare const katex: {
  render(tex: string, el: HTMLElement, opts?: Record<string, unknown>): void;
  renderToString(tex: string, opts?: Record<string, unknown>): string;
};

declare interface Window {
  [key: string]: any;
}

// 应用全局状态（app.js 定义，全站共享）
declare let S: Record<string, any>;
declare const API: string;

// 定义在 index.html 内联 <script> 里的全局——tsc 的 jsconfig 只收 static/js/**，
// 看不到 index.html，这两个会被误报"Cannot find name"。
// ⚠️ 教训：COURSE_CATEGORIES 曾经历过一次真实的反面案例——定义在被误判为
// 死代码删除的 family_tree.js 里，qbank.js/courses.js/mistakes.js 三个活跃
// 页面因此渲染成空白，且 TypeScript 基线是在删除之后才建立的，这个真实
// bug 被当成"预期噪音"悄悄吸收进了基线，从未被察觉，直到手工浏览器验证
// 才发现。跨文件/跨脚本全局一律显式声明在这里，不能靠"反正基线里有一堆
// 报错，多一个少一个看不出来"这种侥幸。
declare function whenMathReady(cb: () => void): void;
declare let _mathReady: boolean;
declare let _mathQueue: Array<() => void>;
