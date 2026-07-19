#!/usr/bin/env python3
"""API Key 配置助手脚本

用法:
    python3 setup_api_key.py                    # 交互式配置
    python3 setup_api_key.py --provider zhipu   # 指定供应商
    python3 setup_api_key.py --key sk-xxxxx     # 直接设置 Key
"""

import sys
import argparse
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

import apex_config


def setup_api_key_interactive(provider: str = None, key: str = None):
    """交互式配置 API Key"""

    print("=" * 60)
    print("Apex AI 引擎 API Key 配置助手")
    print("=" * 60)

    # 检查当前状态
    try:
        config = apex_config.get_config()
        print(f"\n当前配置:")
        print(f"  - api_enabled: {config.api_enabled}")
        print(f"  - api_provider: {config.api_provider}")
        print(f"  - api_key: {'<已设置>' if config.api_key else '<未设置>'}")
        print(f"  - api_model: {config.api_model or '<默认>'}")
    except Exception as e:
        print(f"\n⚠️ 无法读取当前配置: {e}")
        config = None

    # 选择供应商
    if not provider:
        print("\n请选择 API 供应商:")
        print("  1. 智谱 GLM（推荐·免费）")
        print("  2. DeepSeek")
        print("  3. 阿里云百炼")
        print("  4. SiliconFlow")
        print("  5. 自定义")
        print("  6. 清空现有 Key")
        print("  7. 退出")

        choice = input("\n请输入选项 (1-7): ").strip()

        providers = {
            "1": ("zhipu", "智谱 GLM", "https://open.bigmodel.cn/api/paas/v4"),
            "2": ("deepseek", "DeepSeek", "https://api.deepseek.com/v1"),
            "3": ("dashscope", "阿里云百炼", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
            "4": ("siliconflow", "SiliconFlow", "https://api.siliconflow.cn/v1"),
            "5": ("custom", "自定义", ""),
        }

        if choice == "1":
            provider = "zhipu"
            model = "glm-4.7-flash"
            base_url = "https://open.bigmodel.cn/api/paas/v4"
        elif choice == "2":
            provider = "deepseek"
            model = "deepseek-v4-flash"
            base_url = "https://api.deepseek.com/v1"
        elif choice == "3":
            provider = "dashscope"
            model = "qwen-plus"
            base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        elif choice == "4":
            provider = "siliconflow"
            model = ""
            base_url = "https://api.siliconflow.cn/v1"
        elif choice == "5":
            provider = input("请输入供应商名称: ").strip() or "custom"
            model = input("请输入模型名称（如 gpt-4）：").strip() or ""
            base_url = input("请输入 API base URL: ").strip() or ""
        elif choice == "6":
            # 清空 Key
            print("\n🗑️ 正在清空 API Key...")
            apex_config.set_api_key("", data_dir=Path(".apex-data"))
            print("✅ API Key 已清空")
            print("\n请重启服务器使配置生效")
            return
        elif choice == "7":
            print("\n退出配置")
            return
        else:
            print("❌ 无效选项")
            return
    else:
        # 使用指定供应商
        provider_map = {
            "zhipu": ("zhipu", "智谱 GLM", "https://open.bigmodel.cn/api/paas/v4"),
            "deepseek": ("deepseek", "DeepSeek", "https://api.deepseek.com/v1"),
            "dashscope": ("dashscope", "阿里云百炼", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
            "siliconflow": ("siliconflow", "SiliconFlow", "https://api.siliconflow.cn/v1"),
        }
        if provider in provider_map:
            provider, name, base_url = provider_map[provider]
            print(f"\n已选择: {name}")
            model = "glm-4.7-flash" if provider == "zhipu" else "deepseek-v4-flash"
        else:
            provider = "custom"
            model = ""
            base_url = ""

    # 获取或输入 API Key
    if not key:
        if provider == "custom":
            key = input("\n请输入 API Key: ").strip()
        else:
            print(f"\n请从以下平台获取 API Key:")
            if provider == "zhipu":
                print("  1. 访问: https://open.bigmodel.cn/")
                print("  2. 注册账号并创建 API Key")
                print("  3. 复制生成的 Key（格式: xxx.xxx...）")
            elif provider == "deepseek":
                print("  1. 访问: https://www.deepseek.com/")
                print("  2. 注册账号并获取 API Key")
            elif provider == "dashscope":
                print("  1. 访问: https://dashscope.console.aliyun.com/")
                print("  2. 创建 API Key")
            elif provider == "siliconflow":
                print("  1. 访问: https://cloud.siliconflow.cn/")
                print("  2. 创建 API Key")

            key = input("\n请粘贴 API Key: ").strip()
            if not key:
                print("❌ API Key 不能为空")
                return

    # 保存 Key
    print(f"\n正在保存 API Key...")
    print(f"  - 供应商: {provider}")
    print(f"  - 模型: {model or '（自定义）'}")
    print(f"  - Base URL: {base_url or '（自定义）'}")

    try:
        apex_config.set_api_key(key, data_dir=Path(".apex-data"))
        print("✅ API Key 保存成功")

        # 更新配置
        if config:
            apex_config.reset_config_cache()  # 重置缓存
            config = apex_config.get_config()

            print(f"\n更新后的配置:")
            print(f"  - api_enabled: {config.api_enabled}")
            print(f"  - api_provider: {config.api_provider}")
            print(f"  - api_key: '<已设置>'")
            print(f"  - api_model: {config.api_model or '<默认>'}")

            # 验证配置
            print("\n验证配置...")
            try:
                from apex_web.core.cockpit import get_airouter
                airouter = get_airouter()
                health = airouter.health_report()

                print(f"  - 引擎状态: {health['engine']}")
                print(f"  - 就绪状态: {health['workhorse_ready']}")
                print(f"  - 提供商: {', '.join(health['providers_ready'])}")
                print(f"  - 缓存命中率: {health['cache']['hit_rate']}%")

                if health['workhorse_ready']:
                    print("\n🎉 配置成功！AI 引擎已就绪")
                    print("请重启服务器（或等待热更新）后使用 AI 训练舱功能")
                else:
                    print("\n⚠️ 配置保存成功，但引擎未就绪")
                    print("请检查 Key 是否有效，或联系管理员")
            except Exception as e:
                print(f"\n⚠️ 验证失败: {e}")

    except Exception as e:
        print(f"\n❌ 保存失败: {e}")
        import traceback
        traceback.print_exc()
        return


def test_api_key(provider: str = "zhipu", key: str = None):
    """测试 API Key 是否有效"""

    print("=" * 60)
    print("API Key 连接测试")
    print("=" * 60)

    try:
        from apex_web.core.cockpit import get_airouter
        import apex_config

        # 设置 Key
        if key:
            apex_config.set_api_key(key, data_dir=Path(".apex-data"))
            apex_config.reset_config_cache()

        # 获取引擎实例
        airouter = get_airouter()

        # 测试决策
        print(f"\n正在测试 {provider}...")
        decision = airouter.decide(3, "1+1等于几？", task_type="chat")

        if decision.usable:
            print(f"✅ 路由成功")
            print(f"  - Provider: {decision.provider}")
            print(f"  - Model: {decision.model}")
            print(f"  - 原因: {decision.reason}")

            # 尝试简单调用
            print(f"\n正在发起测试请求...")
            result = airouter.free_chat(3, "1+1等于几？", task_type="chat")

            print(f"✅ 请求成功")
            print(f"  - 回复: {result['reply'][:100]}...")
            print(f"  - 推理: {result['reasoning'][:100]}...")
        else:
            print(f"❌ 路由失败")
            print(f"  - 原因: {decision.reason}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()


def main():
    parser = argparse.ArgumentParser(description="Apex AI 引擎 API Key 配置助手")
    parser.add_argument("--provider", choices=["zhipu", "deepseek", "dashscope", "siliconflow", "custom"],
                        help="指定供应商（交互式模式下可选）")
    parser.add_argument("--key", help="直接设置 API Key")
    parser.add_argument("--test", action="store_true", help="测试 API Key 连接")

    args = parser.parse_args()

    if args.test:
        test_api_key(provider=args.provider or "zhipu", key=args.key)
    else:
        setup_api_key_interactive(provider=args.provider, key=args.key)


if __name__ == "__main__":
    main()
