import { Banner } from "@astryxdesign/core/Banner";
import type { Metadata } from "next";
import Link from "next/link";
import LegalPage, { ContactChannel } from "@/components/LegalPage";
import { COLLECTED_OFFICES, PRESERVED_OFFICES, OPERATOR, SITE_NAME, SITE_URL } from "@/lib/site";

const TITLE = "서비스 소개";
const DESCRIPTION =
  "교원모아는 시·도교육청마다 다르게 운영되는 교직원 복지·복무·수당 제도를 한곳에서 비교하고 찾아볼 수 있게 정리한 서비스예요.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/about` },
  openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: `${TITLE} | ${SITE_NAME}`, description: DESCRIPTION, url: `${SITE_URL}/about`, siteName: SITE_NAME },
};

export default function AboutPage() {
  return (
    <LegalPage
      path="/about"
      title={TITLE}
      lead="교원모아는 교육청마다 다르게 운영되는 교직원 복지·복무·수당·연수 제도를 한곳에서 찾아볼 수 있게 정리한 서비스예요. 같은 맞춤형복지제도라도 교육청마다 점수와 청구 기간이 다르고, 기간제교원·교육공무직에게는 또 다른 지침이 적용돼요. 그 차이를 한 화면에서 비교할 수 있게 모았어요."
    >
      <h2>무엇을 볼 수 있나요</h2>
      <ul>
        <li>
          <strong>교육청별 기준</strong> — 교육청별 자료와 전국 공통 자료를 구분해 보여 드려요. 지금은 {COLLECTED_OFFICES.length}개 교육청({COLLECTED_OFFICES.join("·")}) 자료를 모으고 있고, {PRESERVED_OFFICES.join("·")}은 기존 자료만 보존해 보여 드려요. 나머지 교육청도 차례로 넓혀 가요. 우리 교육청의 운영계획과 다른 교육청의 기준을 나란히 확인할 수 있어요.
        </li>
        <li>
          <strong>복지점수·단체보험·건강검진</strong> — 맞춤형복지 운영계획에서 기본점수·변동점수·추가점수와 청구 기간, 단체보험 보장 내용을 정리해요.
        </li>
        <li>
          <strong>복무·휴가·수당</strong> — 연가·병가·육아휴직·가족돌봄휴가의 요건과 증빙서류, 정근수당·성과상여금 같은 수당의 지급 기준을 볼 수 있어요.
        </li>
        <li>
          <strong>기간제교원·교육공무직 전용 지침</strong> — 이들에게 따로 적용되는 복지·복무·임금 지침과 단체협약 해설을 모았어요.
        </li>
        <li>
          <strong>준비서류와 원문</strong> — 지침에 붙은 서식과 증빙서류, 문의처를 함께 보여 드리고, 모든 자료에 원문 주소를 답니다.
        </li>
      </ul>

      <h2>왜 만들었나요</h2>
      <p>
        교직원 복지 정보는 교육청·교육지원청·복지센터 홈페이지의 게시판에 나뉘어 있고, 대부분 HWP·PDF 지침서라 필요한 부분을
        찾기 어려워요. 교원모아는 같은 주제의 자료를 분야와 교육청으로 묶어, &ldquo;우리 교육청에서는 얼마인지&rdquo;를 빠르게
        확인할 수 있게 정리해요.
      </p>

      <h2>자료를 읽을 때 알아 두세요</h2>
      <ul>
        <li>
          <strong>기준 연도</strong> — 운영계획·지침은 보통 1년 단위로 바뀌어요. 글 제목과 원문의 적용 기간을 먼저 확인해 주세요.
        </li>
        <li>
          <strong>교육청 차이</strong> — 같은 이름의 제도라도 교육청 조례·규칙에 따라 점수·기간·대상이 달라요. 다른 교육청 자료를 그대로 적용하면 안 돼요.
        </li>
        <li>
          <strong>최종 판단</strong> — 복지점수 배정과 지급 여부는 소속 기관(학교·교육지원청)의 심사와 내부 결재로 정해져요. 교원모아는 원문을 읽기 쉽게 정리해 보여 드리는 곳이에요.
        </li>
      </ul>

      <h2>실무 팁·공유</h2>
      <p>
        결재선·서류·NEIS에서 막힌 점과 해결법을 <Link href="/community">게시판</Link>에서 나눠요. 실무 팁은 누구나
        끝까지 읽을 수 있고, 쓰기와 댓글은 로그인한 회원만 할 수 있어요. 잘못된 정보 제보나 사이트에 바라는 점은
        &lsquo;건의·제보&rsquo;로 받으며, 이 글은 작성자와 운영자만 볼 수 있어요.
      </p>

      <h2>오류 신고</h2>
      <p>
        원문과 다른 내용을 발견하시면 <Link href="/contact">문의·오류 신고</Link>에 알려 주세요. 원문과 대조해 고치고, 고친 날짜를
        남겨요.
      </p>

      <h2>운영자</h2>
      <div className="not-prose mt-2">
        <Banner status="info" title="복지점수 배정·지급과 최종 자격 판단은 소속 교육청·기관에서 해요. 교원모아는 그 내용을 읽기 쉽게 정리해 보여 드리는 곳이에요." />
      </div>
      <ul>
        <li>운영: {OPERATOR.name}</li>
        <li>
          문의: <ContactChannel email={OPERATOR.email} /> · <Link href="/contact">문의·오류 신고 안내</Link>
        </li>
      </ul>
    </LegalPage>
  );
}
