import { api, call, useAuthStore } from "@kleim/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeliveryAddress } from "../../lib/delivery";

/** “Picked for you” (GET /recommendations): weighted score with up to three reasons per item. */
export function useRecommendations(occasion?: string) {
  const { addressId } = useDeliveryAddress();
  const status = useAuthStore((s) => s.status);
  return useQuery({
    queryKey: ["recommendations", occasion ?? null, addressId, status],
    queryFn: () =>
      call(
        api.GET("/recommendations", {
          params: { query: { occasion, address_id: status === "authenticated" ? addressId : undefined } },
        }),
      ),
  });
}

export function useCatalogTags() {
  return useQuery({
    queryKey: ["catalog-tags"],
    staleTime: 3_600_000,
    queryFn: () => call(api.GET("/catalog/tags")),
  });
}

export interface QuizAnswers {
  styles: string[];
  colours: string[];
  usual_size?: string;
  budget_max?: number;
  occasions: string[];
}

export function useSaveQuiz() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: QuizAnswers) => call(api.POST("/me/style-quiz", { body })),
    onSuccess: (me) => {
      qc.setQueryData(["me"], me);
      void qc.invalidateQueries({ queryKey: ["me"] });
      void qc.invalidateQueries({ queryKey: ["recommendations"] });
      void qc.invalidateQueries({ queryKey: ["products"] });
    },
  });
}
