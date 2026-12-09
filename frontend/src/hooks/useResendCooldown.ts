import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Monotonic timestamp-based countdown for OTP resend throttling.
 * Keeps accurate remaining seconds even when the app is backgrounded.
 */
export function useResendCooldown(defaultSeconds = 60) {
  const [cooldown, setCooldown] = useState(0);
  const endTimeRef = useRef<number>(0);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setInterval(() => {
      const rem = Math.max(0, Math.ceil((endTimeRef.current - Date.now()) / 1000));
      setCooldown(rem);
      if (rem <= 0) {
        endTimeRef.current = 0;
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldown > 0]);

  const startCooldown = useCallback(
    (seconds = defaultSeconds) => {
      const secs = Math.max(1, Math.floor(seconds));
      endTimeRef.current = Date.now() + secs * 1000;
      setCooldown(secs);
    },
    [defaultSeconds]
  );

  const resetCooldown = useCallback(() => {
    endTimeRef.current = 0;
    setCooldown(0);
  }, []);

  return { cooldown, startCooldown, resetCooldown };
}
