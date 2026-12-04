

const loginText = document.querySelector(".title-text .login");

const loginForm = document.querySelector("form.login");

const loginBtn = document.querySelector("label.login");

const signupBtn = document.querySelector("label.signup");

const signupLink = document.querySelector("form .signup-link a");

// Open Signup
signupBtn.onclick = () => {
    loginForm.style.marginLeft = "-50%";
    loginText.style.marginLeft = "-50%";
};

// Open Login
loginBtn.onclick = () => {
    loginForm.style.marginLeft = "0%";
    loginText.style.marginLeft = "0%";
};

// Signup link
signupLink.onclick = (event) => {
    event.preventDefault();
    signupBtn.click();
};
if (document.querySelector("#register-error")) {
    signupBtn.click();
}