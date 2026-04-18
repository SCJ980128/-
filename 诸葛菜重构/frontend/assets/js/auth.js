// ═══════════════════════════════════════════════════════════════════
//  auth.js — 登录/注册逻辑
// ═══════════════════════════════════════════════════════════════════

const auth = {
    init() {
        // Tab 切换
        document.querySelectorAll('.auth-tab').forEach(tab => {
            tab.addEventListener('click', () => {
                document.querySelectorAll('.auth-tab').forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
                const target = tab.dataset.tab;
                document.getElementById('login-form-wrap').classList.toggle('hidden', target !== 'login');
                document.getElementById('register-form-wrap').classList.toggle('hidden', target !== 'register');
            });
        });

        // 登录
        document.getElementById('login-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            const username = document.getElementById('login-username').value.trim();
            const password = document.getElementById('login-password').value;
            if (!username || !password) return toast.error('请输入用户名和密码');

            try {
                const res = await api.login({ username, password });
                api.setToken(res.access_token);
                api.setUser(res.user);
                toast.success('登录成功');
                window.app.showApp();
            } catch (err) {
                toast.error(err.message);
            }
        });

        // 注册
        document.getElementById('register-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            const data = {
                username:  document.getElementById('reg-username').value.trim(),
                password:  document.getElementById('reg-password').value,
                password2: document.getElementById('reg-password2').value,
                nickname:  document.getElementById('reg-nickname').value.trim(),
                email:     document.getElementById('reg-email').value.trim(),
            };
            if (!data.username || !data.password) return toast.error('请填写必填项');
            if (data.password !== data.password2) return toast.error('两次密码不一致');

            try {
                await api.register(data);
                toast.success('注册成功，请登录');
                // 切换到登录 tab
                document.querySelector('[data-tab="login"]').click();
            } catch (err) {
                toast.error(err.message);
            }
        });
    },
};
