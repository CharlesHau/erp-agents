import { Toast, ToastTitle, Toaster, useToastController } from "@fluentui/react-components";

const TOASTER_ID = "erp-toaster";

/** À monter une fois, dans le cadre de l'application. */
export function AppToaster() {
  return <Toaster toasterId={TOASTER_ID} position="top-end" />;
}

export function useNotify() {
  const { dispatchToast } = useToastController(TOASTER_ID);
  return {
    success: (message: string) =>
      dispatchToast(
        <Toast>
          <ToastTitle>{message}</ToastTitle>
        </Toast>,
        { intent: "success", timeout: 4000 },
      ),
  };
}
