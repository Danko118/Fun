import { messages } from "./locale";
export const txt = messages.save;
export const saveErrors: Record<string, string> = {
  get "save.active_game"() {
    return txt.active;
  },
  get "save.unsupported"() {
    return txt["save.unsupported"];
  },
  get "save.invalid"() {
    return txt.invalid;
  },
  get "save.format"() {
    return txt["save.format"];
  },
  get "save.host"() {
    return txt["save.host"];
  },
  get "save.large"() {
    return txt.limit;
  },
  get "claim.taken"() {
    return txt.lost;
  },
  get "claim.reserved"() {
    return txt["claim.reserved"];
  },
  get "claim.code"() {
    return txt["claim.code"];
  },
  get "claim.limit"() {
    return txt["claim.limit"];
  },
};
