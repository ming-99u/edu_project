import type { Metadata } from "next";
import Link from "next/link";
import LegalPage, { CONTACT_BOARD_HREF } from "@/components/LegalPage";
import { OPERATOR, SITE_NAME, SITE_URL } from "@/lib/site";

const TITLE = "문의·오류 신고";
const DESCRIPTION =
  "교원모아 정보가 틀렸거나 바뀌었을 때, 서비스 이용 중 불편한 점이 있을 때 연락하는 방법을 안내해요. 복지점수·복무·수당 문의는 소속 교육청 담당 부서로 해 주세요.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/contact` },
  openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: `${TITLE} | ${SITE_NAME}`, description: DESCRIPTION, url: `${SITE_URL}/contact`, siteName: SITE_NAME },
};

export default function ContactPage() {
  return (
    <LegalPage
      path="/contact"
      title={TITLE}
      lead="정보가 틀렸거나 바뀐 것을 발견하셨다면 알려 주세요. 원문과 대조해서 고치고, 고친 날짜로 정보 확인일을 바꿔요."
    >
      <h2>문의·오류 제보는 게시판으로 받아요</h2>
      <p>
        정보가 틀렸거나 바뀐 것을 발견하셨다면{" "}
        <Link href={CONTACT_BOARD_HREF}>실무 팁·건의 게시판의 &lsquo;건의·제보&rsquo;</Link>에 남겨 주세요. 로그인한 뒤{" "}
        <strong>글쓰기</strong>에서 분류를 &lsquo;건의·제보&rsquo;로 고르면 올라가요. 글쓰기는 스팸을 막으려고 회원만 할 수 있고,
        남긴 글은 <strong>작성한 본인과 관리자만</strong> 볼 수 있어요. 계정·개인 사정을 적어도 괜찮아요.
      </p>
      <ul>
        <li>운영: {OPERATOR.name}</li>
        {OPERATOR.email ? (
          <li>
            이메일: <a href={`mailto:${OPERATOR.email}`}>{OPERATOR.email}</a>
          </li>
        ) : null}
      </ul>
      <p>
        남겨 주신 글을 확인하고, 정보를 고친 경우에는 그 게시판에 댓글로 알려 드려요. 보통 영업일 기준 3일 안에 확인해요.
      </p>

      <h2>오류 신고할 때 적어 주시면 좋은 것</h2>
      <ol>
        <li>제목에 페이지 주소 (예: edu.mmooaa.com/post/…)</li>
        <li>틀린 부분 (예: &ldquo;신청 기간이 12월 31일까지로 바뀌었어요&rdquo;)</li>
        <li>바른 정보를 확인한 곳 (공고문 링크, 담당 기관 안내 등)</li>
      </ol>

      <h2>이런 문의는 공식 기관으로 해 주세요</h2>
      <p>
        교원모아는 <strong>교육청 공식 사이트가 아니라서</strong> 복지점수 배정, 신청 접수, 지급 일정, 개인 서류 확인은 할 수 없어요.
        아래 기관이나 각 상세 페이지에 적힌 담당 기관으로 문의해 주세요.
      </p>
      <ul>
        <li>
          교육 행정·학사: 시·도교육청 대표전화 <strong>1396</strong> ·{" "}
          <a href="https://www.moe.go.kr" target="_blank" rel="noopener noreferrer">교육부</a>
        </li>
        <li>
          맞춤형복지·단체보험: 소속 교육청 담당 부서 (자료의 문의처 참고)
        </li>
        <li>
          교원 연금·공제: 교직원공제회 <strong>1577-3311</strong> ·{" "}
          <a href="https://www.ktcu.or.kr" target="_blank" rel="noopener noreferrer">교직원공제회</a>
        </li>
        <li>
          창업 지원: <a href="https://www.k-startup.go.kr" target="_blank" rel="noopener noreferrer">K-Startup</a>
        </li>
        <li>
          청년 정책: <a href="https://www.youthcenter.go.kr" target="_blank" rel="noopener noreferrer">온통청년</a>
        </li>
      </ul>

      <h2>개인정보·계정 관련</h2>
      <p>
        회원 탈퇴는 로그인 후 <Link href="/mypage">찜한 자료</Link> 화면 맨 아래에서 바로 할 수 있어요. 그 밖의 내 정보 열람·수정·삭제는{" "}
        <Link href={CONTACT_BOARD_HREF}>실무 팁·건의 게시판의 &lsquo;건의·제보&rsquo;</Link>에 가입한 계정(이메일 또는 소셜 로그인 종류)을 적어
        남겨 주세요. 자세한 내용은 <Link href="/privacy">개인정보처리방침</Link>을 확인해 주세요.
      </p>
    </LegalPage>
  );
}
