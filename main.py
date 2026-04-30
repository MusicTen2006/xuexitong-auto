import time
import random
import os
import logging
from playwright.sync_api import sync_playwright, TimeoutError

# 日志配置（方便你查看运行状态）
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# 读取GitHub Secrets里的账号配置（不用改，沿用你之前设置的）
USERNAME = os.getenv("LEARNING_USERNAME")
PASSWORD = os.getenv("LEARNING_PASSWORD")
COURSE_URL = os.getenv("COURSE_URL")

# -------------------------- 工具函数（模拟真人操作，防检测+稳定） --------------------------
def random_sleep(min_s: float = 2, max_s: float = 5):
    """随机延时，完全模拟真人操作，杜绝高频操作触发风控"""
    time.sleep(random.uniform(min_s, max_s))

def wait_page_stable(page, timeout: int = 10000):
    """等待页面完全加载稳定，避免元素找不到导致脚本卡死"""
    page.wait_for_load_state("networkidle", timeout=timeout)
    random_sleep(2, 3)

def auto_handle_popup(page):
    """自动处理所有学习通弹窗/提示框，解决99%的卡顿问题（完全适配你提供的页面）"""
    popup_handles = [
        {"text": "去学习", "action": "click"},
        {"text": "继续学习", "action": "click"},
        {"text": "知道了", "action": "click"},
        {"text": "不保存", "action": "click"},
        {"text": "取消", "action": "click"},
        {"text": "今日视频任务点完成数已达上限", "action": "exit"},
        {"text": "今日视频观看时长已达上限", "action": "exit"},
        {"text": "请输入验证码", "action": "alert"},
    ]

    for handle in popup_handles:
        try:
            if page.locator(f"text={handle['text']}").is_visible(timeout=1500):
                if handle["action"] == "click":
                    page.locator(f"text={handle['text']}").click()
                    logger.info(f"✅ 自动处理弹窗: {handle['text']}")
                    random_sleep()
                elif handle["action"] == "exit":
                    logger.error(f"❌ 触发平台限制: {handle['text']}，脚本自动停止")
                    page.close()
                    exit(0)
                elif handle["action"] == "alert":
                    logger.warning(f"⚠️ 出现验证码，脚本暂停等待，10秒后重试")
                    time.sleep(10)
        except:
            continue

# -------------------------- 核心功能实现 --------------------------
def get_unfinished_chapters(page):
    """扫描全课程目录，识别所有未完成任务点的章节，返回未完成章节列表"""
    unfinished_chapters = []
    try:
        # 等待目录加载完成
        page.locator("text=待完成任务点").wait_for(timeout=10000)
        # 获取所有带待完成任务点的章节元素
        chapter_elements = page.locator("li:has-text('待完成任务点')").all()

        for chapter in chapter_elements:
            chapter_name = chapter.inner_text()
            unfinished_chapters.append({
                "name": chapter_name,
                "element": chapter
            })
            logger.info(f"📌 扫描到未完成章节: {chapter_name}")

        if not unfinished_chapters:
            logger.info("🎉 全课程所有任务点已完成，脚本结束")
            exit(0)

        logger.info(f"✅ 本次共扫描到 {len(unfinished_chapters)} 个未完成章节")
        return unfinished_chapters

    except TimeoutError:
        logger.warning("⚠️ 未找到目录任务点，刷新页面重试")
        page.reload()
        wait_page_stable(page)
        return get_unfinished_chapters(page)

def enter_video_page(page):
    """进入章节后，自动选择「视频」选项卡，精准定位视频播放页"""
    try:
        # 自动点击视频选项（适配你提供的章节结构：讲义/课件/视频/测验）
        video_tab = page.locator("text=视频").first
        if video_tab.is_visible(timeout=5000):
            video_tab.click()
            logger.info("✅ 成功切换到视频播放页")
            wait_page_stable(page)
            return True
        else:
            logger.warning("⚠️ 当前章节无视频任务点，跳过")
            return False
    except:
        logger.warning("⚠️ 视频选项卡未找到，跳过当前章节")
        return False

def play_video_normal(page):
    """1倍速正常播放视频，等待视频完成，全程模拟真人观看"""
    try:
        # 穿透学习通双层iframe，定位视频元素
        outer_iframe = page.frame_locator("iframe[class*='ans-iframe']")
        video_iframe = outer_iframe.frame_locator("iframe")
        video_element = video_iframe.locator("video")

        # 等待视频加载完成
        video_element.wait_for(timeout=15000)
        random_sleep()

        # 1倍速正常播放，静音（不影响后台运行），无任何倍速操作
        page.evaluate("""() => {
            const iframe = document.querySelector('iframe');
            if (!iframe) return;
            const innerIframe = iframe.contentDocument.querySelector('iframe');
            if (!innerIframe) return;
            const video = innerIframe.contentDocument.querySelector('video');
            if (video) {
                video.muted = true;
                video.playbackRate = 1.0; // 固定1倍速，完全正常播放
                video.play();
                console.log("视频开始正常播放，倍速1.0x");
            }
        }""")
        logger.info("▶️ 视频开始正常播放（1倍速）")

        # 循环检测视频播放状态，直到播放完成
        while True:
            auto_handle_popup(page)
            random_sleep(30, 60) # 每30-60秒检测一次，模拟真人观看，不高频请求

            # 检测视频是否播放完成
            is_finished = page.evaluate("""() => {
                const iframe = document.querySelector('iframe');
                if (!iframe) return false;
                const innerIframe = iframe.contentDocument.querySelector('iframe');
                if (!innerIframe) return false;
                const video = innerIframe.contentDocument.querySelector('video');
                const finishIcon = innerIframe.contentDocument.querySelector('.finish-icon, .video-finish');
                // 视频播放结束 或 出现完成图标，判定为完成
                return (video && video.ended) || (finishIcon && finishIcon.offsetParent !== null);
            }""")

            if is_finished:
                logger.info("✅ 当前视频播放完成，任务点已完成")
                break

            # 检测视频是否暂停，自动续播
            is_paused = page.evaluate("""() => {
                const iframe = document.querySelector('iframe');
                if (!iframe) return false;
                const innerIframe = iframe.contentDocument.querySelector('iframe');
                if (!innerIframe) return false;
                const video = innerIframe.contentDocument.querySelector('video');
                return video && video.paused && !video.ended;
            }""")

            if is_paused:
                page.evaluate("""() => {
                    const iframe = document.querySelector('iframe');
                    if (!iframe) return;
                    const innerIframe = iframe.contentDocument.querySelector('iframe');
                    if (!innerIframe) return;
                    const video = innerIframe.contentDocument.querySelector('video');
                    if (video) video.play();
                }""")
                logger.info("⏯️ 视频被暂停，已自动续播")

    except Exception as e:
        logger.error(f"❌ 视频播放异常: {str(e)}")
        raise

# -------------------------- 主运行流程 --------------------------
def main():
    with sync_playwright() as p:
        # 浏览器启动配置（适配GitHub云端无头运行，防检测）
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
                "--disable-background-timer-throttling",
                "--disable-backgrounding-occluded-windows"
            ]
        )
        # 浏览器上下文伪装，完全模拟真人浏览器环境
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            ignore_https_errors=True
        )
        # 隐藏自动化特征，规避学习通风控检测
        context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]});
            Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh']});
            window.chrome = {runtime: {}};
        """)
        page = context.new_page()
        # 模拟真人鼠标移动，进一步降低风控风险
        page.mouse.move(random.randint(100, 500), random.randint(100, 500))

        try:
            # 1. 登录学习通
            logger.info("===== 开始登录学习通 =====")
            page.goto("https://passport2.chaoxing.com/login", timeout=30000)
            wait_page_stable(page)
            auto_handle_popup(page)

            # 输入账号密码，模拟真人输入节奏
            page.fill("#phone", USERNAME)
            random_sleep(1, 2)
            page.fill("#pwd", PASSWORD)
            random_sleep(1, 2)
            page.click("#loginBtn")
            wait_page_stable(page, timeout=15000)
            logger.info("✅ 登录成功")

            # 2. 进入课程首页
            logger.info("===== 进入目标课程 =====")
            page.goto(COURSE_URL, timeout=30000)
            wait_page_stable(page)
            auto_handle_popup(page)
            logger.info("✅ 课程首页加载完成，开始扫描未完成任务点")

            # 3. 主循环：扫描未完成章节 → 进入视频页 → 正常播放 → 循环直到全部完成
            while True:
                # 扫描未完成章节
                unfinished_chapters = get_unfinished_chapters(page)
                # 遍历未完成章节
                for chapter in unfinished_chapters:
                    logger.info(f"===== 开始处理章节: {chapter['name']} =====")
                    # 点击进入章节
                    chapter["element"].click()
                    wait_page_stable(page)
                    auto_handle_popup(page)

                    # 进入视频播放页
                    has_video = enter_video_page(page)
                    if not has_video:
                        continue

                    # 正常播放视频，直到完成
                    play_video_normal(page)
                    random_sleep(3, 5)

                    # 返回课程目录，处理下一个未完成章节
                    page.goto(COURSE_URL)
                    wait_page_stable(page)
                    auto_handle_popup(page)
                    logger.info(f"✅ 章节 {chapter['name']} 处理完成")

        except Exception as e:
            logger.error(f"💥 全局运行异常: {str(e)}，即将重试")
        finally:
            browser.close()
            logger.info("🔚 本轮任务结束，浏览器已关闭")

if __name__ == "__main__":
    main()
