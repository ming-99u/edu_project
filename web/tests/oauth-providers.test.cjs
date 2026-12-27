// 약관·개인정보처리방침의 소셜 가입 문구는 enabledProviders() 를 따른다.
// 키 없이 "카카오·네이버·구글로 가입" 이라고 적혀 있던 적이 있다 — 공개된 법적 문서가 사실과 달랐다.
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/oauth-providers.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText;
const mod = { exports: {} };
new Function('exports', 'require', 'module', code)(mod.exports, require, mod);
const { PROVIDER_META, PROVIDER_ORDER, enabledProviders, enabledProviderNames, providerCredentials } = mod.exports;

const KEYS = [
  ...['KAKAO', 'NAVER', 'GOOGLE'].flatMap((k) => [`${k}_CLIENT_ID`, `${k}_CLIENT_SECRET`]),
  'GOOGLE_OAUTH_CLIENT_ID',
  'GOOGLE_OAUTH_CLIENT_SECRET',
  // 예전 문서가 안내하던 이름 — 코드가 읽지 않으므로 켜지면 안 된다
  'AUTH_GOOGLE_ID',
  'AUTH_GOOGLE_SECRET',
];

/** env 를 그 조합으로 바꿔 놓고 fn 을 돌린다 — enabledProviders 는 부를 때마다 env 를 읽는다 */
function inEnv(env, fn) {
  const saved = Object.fromEntries(KEYS.map((k) => [k, process.env[k]]));
  for (const k of KEYS) delete process.env[k];
  Object.assign(process.env, env);
  try {
    return fn();
  } finally {
    for (const k of KEYS) saved[k] === undefined ? delete process.env[k] : (process.env[k] = saved[k]);
  }
}

// 키가 없으면 소셜은 없는 것 — 약관은 "이메일로 가입" 만 적는다
inEnv({}, () => {
  assert.deepEqual(enabledProviders(), []);
  assert.equal(enabledProviderNames(), '');
});

// 아이디만 있고 시크릿이 없으면 켜지지 않는다 (눌러봐야 에러만 나는 버튼)
inEnv({ KAKAO_CLIENT_ID: 'x' }, () => assert.deepEqual(enabledProviders(), []));

// 켜진 것만, PROVIDER_ORDER 순서로 (넣은 순서가 아니다)
inEnv({ NAVER_CLIENT_ID: 'x', NAVER_CLIENT_SECRET: 'y', KAKAO_CLIENT_ID: 'a', KAKAO_CLIENT_SECRET: 'b' }, () => {
  assert.deepEqual(enabledProviders(), ['kakao', 'naver']);
  assert.equal(enabledProviderNames(), '카카오·네이버');
});

inEnv({ GOOGLE_CLIENT_ID: 'a', GOOGLE_CLIENT_SECRET: 'b' }, () => {
  assert.deepEqual(enabledProviders(), ['google']);
  assert.equal(enabledProviderNames(), '구글');
  assert.deepEqual(providerCredentials('google'), { clientId: 'a', clientSecret: 'b' });
});

// GOOGLE_OAUTH_* fallback 쌍만 있어도 구글이 켜진다 (다른 모아 사이트와 같은 이름)
inEnv({ GOOGLE_OAUTH_CLIENT_ID: 'oa', GOOGLE_OAUTH_CLIENT_SECRET: 'ob' }, () => {
  assert.deepEqual(enabledProviders(), ['google']);
  assert.deepEqual(providerCredentials('google'), { clientId: 'oa', clientSecret: 'ob' });
});

// 기본 쌍이 완전하면 기본 쌍이 우선한다
inEnv(
  { GOOGLE_CLIENT_ID: 'a', GOOGLE_CLIENT_SECRET: 'b', GOOGLE_OAUTH_CLIENT_ID: 'oa', GOOGLE_OAUTH_CLIENT_SECRET: 'ob' },
  () => assert.deepEqual(providerCredentials('google'), { clientId: 'a', clientSecret: 'b' })
);

// 쌍을 섞지 않는다 — 기본 아이디 + fallback 시크릿만으로는 켜지지 않는다
inEnv({ GOOGLE_CLIENT_ID: 'a', GOOGLE_OAUTH_CLIENT_SECRET: 'ob' }, () => {
  assert.deepEqual(enabledProviders(), []);
  assert.equal(providerCredentials('google'), null);
});

// 기본 쌍이 반쪽이면 완전한 fallback 쌍으로 넘어간다
inEnv({ GOOGLE_CLIENT_ID: 'a', GOOGLE_OAUTH_CLIENT_ID: 'oa', GOOGLE_OAUTH_CLIENT_SECRET: 'ob' }, () => {
  assert.deepEqual(providerCredentials('google'), { clientId: 'oa', clientSecret: 'ob' });
});

// 공백뿐인 값은 없는 것으로 본다
inEnv({ GOOGLE_CLIENT_ID: '  ', GOOGLE_CLIENT_SECRET: 'b' }, () => {
  assert.deepEqual(enabledProviders(), []);
});

// 예전 문서 이름(AUTH_GOOGLE_*)만으로는 켜지지 않는다 — 문서 쪽을 고친 이유
inEnv({ AUTH_GOOGLE_ID: 'a', AUTH_GOOGLE_SECRET: 'b' }, () => {
  assert.deepEqual(enabledProviders(), []);
  assert.equal(providerCredentials('google'), null);
});

// 준비 중 UI — SocialButtons 는 구글이 꺼져 있어도 비활성 버튼을 남긴다
const socialButtons = fs.readFileSync(path.join(__dirname, '../components/SocialButtons.tsx'), 'utf8');
assert.match(socialButtons, /id === "google"/, '구글은 꺼져 있어도 버튼 자리를 보여 준다');
assert.match(socialButtons, /준비 중/, '꺼진 구글 버튼은 준비 중으로 표시한다');
assert.match(socialButtons, /disabled=\{!ready\}/, '준비 중 버튼은 눌리지 않는다');

// 문서·예시가 코드가 읽는 이름을 안내한다 (AUTH_GOOGLE_* 로 되돌아가지 않게)
for (const doc of ['../../.env.example', '../../docs/setup.md']) {
  const text = fs.readFileSync(path.join(__dirname, doc), 'utf8');
  assert.match(text, /GOOGLE_CLIENT_ID/, `${doc} 에 GOOGLE_CLIENT_ID 안내가 있어야 한다`);
  assert.doesNotMatch(text, /AUTH_(GOOGLE|KAKAO|NAVER)_(ID|SECRET)/, `${doc} 에 옛 이름이 남아 있다`);
}

// 산문용 짧은 이름이 세 곳 모두 있어야 한다 (없으면 문구에 undefined 가 찍힌다)
for (const id of PROVIDER_ORDER) assert.ok(PROVIDER_META[id].short, id);

console.log('OAuth provider gating checks passed');
