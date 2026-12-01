import { LoginForm } from "@/components/LoginForm";
import { LoginPitch } from "@/components/LoginPitch";

export default function LoginPage() {
  return (
    <div className="login-split">
      <LoginPitch />
      <LoginForm />
    </div>
  );
}
