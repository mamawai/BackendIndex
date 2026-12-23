import amazon from "@lobehub/icons-static-svg/icons/aws.svg";
import anthropic from "@lobehub/icons-static-svg/icons/anthropic.svg";
import cohere from "@lobehub/icons-static-svg/icons/cohere.svg";
import deepseek from "@lobehub/icons-static-svg/icons/deepseek.svg";
import google from "@lobehub/icons-static-svg/icons/google.svg";
import meta from "@lobehub/icons-static-svg/icons/meta.svg";
import minimax from "@lobehub/icons-static-svg/icons/minimax.svg";
import mistral from "@lobehub/icons-static-svg/icons/mistral.svg";
import moonshot from "@lobehub/icons-static-svg/icons/moonshot.svg";
import nvidia from "@lobehub/icons-static-svg/icons/nvidia.svg";
import openai from "@lobehub/icons-static-svg/icons/openai.svg";
import qwen from "@lobehub/icons-static-svg/icons/qwen.svg";
import reflection from "@lobehub/icons-static-svg/icons/reflection.svg";
import stepfun from "@lobehub/icons-static-svg/icons/stepfun.svg";
import tencent from "@lobehub/icons-static-svg/icons/tencent.svg";
import upstage from "@lobehub/icons-static-svg/icons/upstage.svg";
import xai from "@lobehub/icons-static-svg/icons/xai.svg";
import xiaomi from "@lobehub/icons-static-svg/icons/xiaomimimo.svg";
import zai from "@lobehub/icons-static-svg/icons/zai.svg";

const LOGOS: Record<string, { src: string }> = {
  Alibaba: qwen,
  Amazon: amazon,
  Anthropic: anthropic,
  Cohere: cohere,
  DeepSeek: deepseek,
  Google: google,
  Meta: meta,
  MiniMax: minimax,
  "Mistral AI": mistral,
  "Moonshot AI": moonshot,
  NVIDIA: nvidia,
  OpenAI: openai,
  "Reflection AI": reflection,
  StepFun: stepfun,
  Tencent: tencent,
  Upstage: upstage,
  xAI: xai,
  Xiaomi: xiaomi,
  "Z.ai": zai,
};

/** 厂商标志，跟文字一个颜色，大小跟字号走；没有标志的厂商用首字母 */
export function LabLogo({ lab }: { lab: string }) {
  const logo = LOGOS[lab];
  return logo ? (
    <i className="logo" style={{ maskImage: `url("${logo.src}")` }} aria-hidden="true" />
  ) : (
    <i className="logo letter" aria-hidden="true">
      {lab[0]}
    </i>
  );
}
